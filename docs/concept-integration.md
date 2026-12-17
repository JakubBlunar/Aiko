# Concept integration contract (L24)

Concepts are the **upstream source of truth** for the durable views Aiko
holds of the user, herself, and the relationship. A deriver that overlaps
a concept kind **composes from active concepts** and falls back to its own
raw derivation only when the concept layer is sparse/immature. This file
is the contract: the one read path, the routing rules, and the
direction-of-truth table.

## Reviewing the T3 concept selection pilot

Ordinary chat records a local comparison after a completed reply when
`memory.concept_selection_shadow_enabled` is enabled (default). The live
selector, rendered messages, exposure accounting and recall gate keep their
existing paths. The final assembly passes private candidate data to post-turn
diagnostics. Previews and discarded assemblies cannot publish a comparison.
The experiment uses the existing turn embedding and local graph reads. It has
no worker, model call or embedding request of its own.

Run `python -m scripts.review_concept_shadow --limit 100 --examples 5` from
the checkout. The report opens the chat database read-only. Add `--session`
to focus on a chat, `--version 5` for current comparisons (4 for the prior sample), or
`--examples 0` for counts alone. The report counts receipts by version and
groups graph decisions by reason. SQLite keeps the
latest 512 receipts keyed to the actual user and assistant messages.
Deleting either message removes its receipt. Completed turns without a
candidate pool appear under their skip reason.

Read each sequence of flexible concept IDs from left to right:

1. **Live** records the production picks in render order. `visible` separately
   identifies concepts that survived final region packing, including pinned items.
2. **Ranked** compares the current eligible pool against the same flexible
   slot count and estimated token spend. The first flexible concept favours an
   already matched scope with turn vocabulary, then compares the
   existing turn and label embeddings in coarse similarity bands, then shared
   wording. With incomplete vectors it uses shared wording alone before the usual
   scope, evidence and relevance checks. The selector reserves slots and tokens
   for selected boundaries. It can leave a slot empty when
   another concept adds no new detail beyond covered direct evidence.
3. **Seeded** draws the same number of starting concepts from the eligible
   core shortlist already fetched before the pinned cut. It ranks them by their
   turn wording, connection to active clusters and the existing embedding.
   An alternate seed must cover a detail missing from the ranked and visible
   concepts, memory text and live seeds, and reach a cluster beyond the live
   starting points. When the lead has a usable embedding, the seed must also
   match its similarity band or better. The extra bounded walk runs only if
   such a seed wins a place. A bare continuation skips the walk. Scoped preferences
   and generalizations outside the production pool await ordinary admission.
4. **Combined** lets an adjacent short follow-up reuse an eligible concept by
   ID, including one outside the new shortlist. Carry requires the same
   session and owner, a gap of at most 15 minutes, compatible context and
   an unchanged, checkable source revision. Missing, large or indirect-only
   evidence sets receive no continuity boost. An explicit correction or topic
   switch clears the boost. A bare continuation can preserve the previous
   order. A turn that supplies its own subject ranks its lead on that turn.

Version 4 spends at most one optional slot on an identical label with the
same owner, subject, kind and status. Visible pins count. Explicit scopes
and boundaries stay distinct. This only changes the comparison receipts.
Stored evidence and live choices are unchanged.

Version 3 can leave the entire optional set empty. A substantive closing
sentence supplies the focus words. A short trailing fragment or bare
continuation keeps the earlier subject available. With a new subject,
the whole-turn vector alone cannot resurrect the earlier sentence, and
a shared boundary cannot authorize unrelated carry. The shadow keeps
selected boundaries even when they are the only remaining entries.

Outside those pivots a paraphrase without common words can qualify
when all vectors are available. The strongest cosine band must reach
0.7, or reach 0.6 with a margin of at least two tenths. These exploratory
thresholds use cosine rounded to tenths. The experiment also sets aside
optional labels with relative wording at least 24 hours after creation.
That age screen can miss renewals. It changes no stored claim.
`selection_outcomes` distinguishes a topical set, boundaries alone,
an empty selection and no available slots.

Use the actual reply, saved concept labels and winner reasons to judge whether
a different selection supplied a missing premise, repeated one, or pulled
attention away from the new story. Check unchanged examples too. Selection
disagreements measure opportunities. The adjacent-turn count compares how
many leading flexible concept IDs repeat in each sequence. It is an ordering
measure. Alternate wording, provider cache hits
and better replies require a separate replay or active trial.

## The one read path: `ConceptView`

In ordinary chat, user boundary and communication-style candidates backed
by a scoped preference share one selection pass across the pinned, relevant
and associated concepts. The pass checks the activity, exceptions and validity
when available. A direct recall question can retrieve the earlier request by
subject. Rephrasings of the same source and scope contribute one preference
note. Its wording comes from the current user receipts, or from the stored
note for older memories with a literal activity qualifier.
An explicit request for a walkthrough or a brief answer can put an opposing
detail preference aside for that reply. The next selection starts fresh.
When the original report limits a choice to one answer or says it is
temporary, style synthesis skips it as evidence of a standing preference.

The shared-moment detector can review a user's reminder about a missed or
welcomed response under its usual turn and cooldown limits. A saved exchange
keeps the original speaker, quote and occasion. Reprocessing the same cited
reminder has one admission key. Similar reminders on later days can each
supply their own evidence. During relationship-ritual synthesis, Aiko can
compare up to eight such exchanges and cite a matching subset spanning at
least three days. A wish can establish what someone welcomed while leaving
open whether the gesture happened. Active ritual concepts enter ordinary
chat through topical selection when the conversation matches an occasion
phrase grounded in a cited memory. A short dated quote can remind her who
welcomed the response and who initiated it. Aiko decides whether a familiar gesture
fits the current invitation, including when someone changes their mind.

Every deriver / background worker / prompt-time consumer reads concepts
through a single facade — [`ConceptView`](../app/core/concepts/concept_view.py)
— never through `ConceptStore` directly, and never by re-resolving evidence
or cluster labels itself.

`ConceptView` is constructed from:

- a `ConceptStore` (required), plus
- an optional `topic_graph` and optional `memory_store`.

So a worker takes **one** dependency and gets both "which concepts?" and
"resolve their grounding". Build it with
[`concept_view_from(host)`](../app/core/concepts/concept_view.py), which
reads the host's `_concept_store` / `_topic_graph` / `_memory_store`, or
construct it directly.

| method | question it answers |
| --- | --- |
| `core(subject=, kind=, min_confidence=, limit=)` | "the high-confidence concepts about X" (always-on / who-they-are; turn-agnostic) |
| `core_lane(limit=, openness_slots=, ...)` | "the concepts pinned into every turn" (balanced across `core_always_on` kinds, plus the openness reserve) |
| `relevant(embedding, subject=, kind=, k=, min_sim=)` | "the concepts nearest this turn" (wraps the one `ConceptStore.nearest` primitive) |
| `for_target(target, subject=, ...)` | "the concepts that feed *my* prompt block / subsystem" (the plug-in seam) |
| `for_consumer(consumer, subject=)` | "the concepts *I* get to think with" — the declared diet, budgeted and kind-balanced (the worker seam) |
| `for_cluster(rep_id, kinds=)` | "the concepts spanning this topic cluster" (interest-map annotation seam) |
| `evidence_labels(concept_id, limit=)` | "the human-readable grounding behind this concept" |
| `evidence_independence(concept_id, max_nodes=256)` | "how many recorded source groups support it, in shadow mode?" |

Selection methods degrade to `[]` when the store is missing, and evidence /
cluster resolution returns only what it can when `topic_graph` /
`memory_store` are absent — a consumer that only needs concept lookup can
construct the view with the store alone.

## Shadow evidence independence (L49 / L55)

Ordinary chat can compare two original user reports when asked “How many times
did my bike chain slip?” The archive scans up to 400 recent messages in the
owner's past 14 days. It can recognize an explicit recurrence or a repair tied
to the earlier incident, including “that chain problem.” The reply scopes its
count to those reports. Ambiguous or competing mentions leave the count open.
The comparison rereads the source text each time and changes no memory rows
or concept evidence weights.

`evidence_independence` is an on-demand diagnostic, not a new confidence model.
It never changes promotion, retrieval, diets, explicit boundary handling or
`distinct_source_count`. The existing MCP `get_concept_provenance` accepts
`include_independence=true` to include it for the resolved concept ID. Ordinary
calls do not compute it. Missing stores produce an incomplete report, not zero
support presented as a complete assessment. No raw text or roots are added to
the shadow report; the surrounding provenance response still contains labels.

For uncaptured legacy sources, the resolver follows positive `evidence` edges through concepts, current topic
cluster members and topic digests' existing `source_ids`. The diagnostic
can also match a direct original message in the concept owner's remembered
sessions to the same message ID behind a memory. Assistant messages count as
reflections. Missing or unscoped direct messages remain unknown. This live
lookup does not change frozen manifests or validate the text of the claim.
Duplicate and transitively overlapping root sets form
one conservative support group. A derivation never contributes its own vote;
negative and zero-strength edges are not support. Cycles, missing nodes and
traversal limits remain visible in `issues`, with `complete=false`. Resolution
visits at most 256 nodes and 12 graph levels by default and never warms or
rebuilds the topic graph.

Memory admission already validates citations against the input transcript. New
inline/extractor admissions also retain `admission.input_message_ids`, restricted
to the admitted subject's messages in that session. With at least one validated
citation, this window records possible correlation between repeated or
overlapping extractions. A window alone cannot ground a claim. Existing rows
use their available source-message pointers; no historical provenance is invented.

The report contains `known_support_groups`, `root_count`, `unknown_sources`,
`by_category`, `excluded_reflections`, the stored distinct-source count and the
direct positive source-node count. Categories distinguish testimony, model
inference, model reflection and externally cited observations. The latter uses
knowledge rows' HTTP(S) source URLs (fragments removed): it describes their
external origin, not a guarantee that the model's summary follows from the page.
Self notes, reflections, diaries, pre-thoughts and goal-progress notes add no
independent corroboration. A versioned reflective transcript receipt contributes
its recorded message IDs to `root_count` as generation context. Those roots are
excluded from `known_support_groups`. This applies to current resolution and new
frozen captures. Older frozen captures retain their recorded coverage. Unknown
lineage adds no vote, but is not discarded from the completeness diagnostic.

For user identity proposals, a group consisting only of recognizable
one-off intentions cannot establish a lasting connection. An explicit
sequence in the label or rationale needs both actions in the same order
in a cited observation. The same check applies before reinforcing an
ordered target by ID or similarity. It uses existing memory content,
without merging topics or changing the similarity threshold. This
conservative vocabulary check can miss paraphrases or unsupported intent.
It does not adjudicate every member of an older evidence set.

**Limits.** Disjoint messages can still describe one episode; distinct URLs can
copy one source. Conversely, overlapping input windows can conservatively merge
genuinely separate observations. Cluster membership and referenced memory rows
are current, not frozen historical manifests. Old admissions without window IDs
cannot recover correlation, and deduplicated writes that never persisted a new
source cannot be reconstructed. Recorded message IDs are not revalidated against
the current transcript on every read. Consequently `complete` means the recorded
lineage resolved within budget, not that causal independence or entailment was
proved. Do not tune promotion from these counts before a shadow audit.

L55's initial versioned synthetic corpus is
[`tests/fixtures/reasoning_l55.json`](../tests/fixtures/reasoning_l55.json), run by
[`test_concept_evidence_lineage.py`](../tests/test_concept_evidence_lineage.py).
Its ten cases pin duplicate extraction, independent episodes, overlapping windows,
unknown imports, external sources and reflection feedback. Additional integration
tests cover shared meta-concept ancestry, summaries, clusters, cycles, deleted
memories, budgets and one-statement boundary compatibility. All run without model
calls or personal conversation. This is a deterministic accounting baseline, not
a model reasoning benchmark. Contextual reasoning, revision, counterfactuals,
held-out contextual reasoning and full conversational model trials remain later L55 work.

### Frozen admission provenance (8 Oct 2026)

New genuine support captures content-free roots before synthesis and persists
the admitted source revision in `concept.support_manifest:<concept>:<type>:<id>`.
This includes accepted capped support without adding evidence edges. Replays and
baseline-only legacy sources do not invent historical manifests. Reports prefer
these snapshots over current derivations and distinguish `frozen`, `mixed` and
`current` lineage bases, with frozen/live source counts.

Capture is bounded at 64 traversed nodes / 32 KiB per source; reports read at
most 128 receipts per concept within the shared traversal budget. Missing,
failed or oversized captures remain incomplete, not proof of no support.
Deleted source rows invalidate their frozen receipts. Only the latest admitted
revision is kept per concept/source; source-pair storage grows with observed
pairs but is not mirrored alongside embeddings. Historic uncaptured lineage
retains the approximation limits above; no backfill is invented.

Memory deduplication now preserves bounded, typed observation roots on the
canonical row (64 observations / 32 KiB). Repeated extraction of the same
observation does not mutate this metadata or refresh support. New source roots
can survive without another memory row. Truncation remains explicitly unknown;
separate message IDs still do not prove separate causal episodes.

### Opt-in L55 decision evaluation

`python scripts/evaluate_concept_reasoning.py --model <installed-model>` runs
the synthetic decision cases through the existing Ollama client (corpus v4 also
contains deterministic L50 context contrasts).
Baseline, roots-only ablation and accounted-summary variants share fixed
questions and criteria. Metrics include correctness, unsupported assertions,
appropriate abstention, invented/insufficient citations, malformed output,
tokens and latency. No generated answer, private conversation, chat history or
install configuration is written. These task-specific support requirements are
evaluation criteria, not new lifecycle promotion thresholds.

Defaults bound execution to 30 calls, 300 seconds checked between calls, 256
generated tokens and a 30-second request timeout. `--max-calls`, `--max-seconds`,
`--variants` and `--repeats` allow smaller runs and repeated comparisons. Use an
already-running model; do not load a second large model for this check.
Deterministic tests use a fake client and make no model calls.

An exploratory six-case comparison on 8 Oct 2026 with
`baytout3/qwen3.5-uncensored:9b` scored baseline 1/6, roots-only 5/6 and
accounted 3/6, with no malformed outputs. The summary is therefore not an
automatic reasoning improvement. This is a tiny synthetic accounting task,
not a live companion-quality benchmark or calibrated probability. No promotion,
prompt injection or surfacing budget changed from it.

Corpus v4 adds six synthetic troubleshooting episodes: interrupted constraints,
disconfirmation, unsupported diagnosis, unrelated topic, cancellation and an
explicit constraint correction. Run them explicitly with
`python scripts/evaluate_concept_reasoning.py --suite working-model --model <installed-model>`.
The default variants are `baseline`, `working-model`, `no-constraints`,
`no-hypotheses` and `no-result`. Every variant receives the same age-tagged
transcript; only the derived working notes differ. All share the existing call,
request-timeout and output limits. Thirty calls cover one complete six-by-five
comparison; a budget-stopped report is incomplete, not a balanced comparison.

Frozen criteria score the action and exact citation sets separately from prose:
applicable constraint retention, rejection of disconfirmed hypotheses, unsupported
assertions and appropriate abstention. Component counters alone are not accuracy;
`correct` also requires the right action and every expected citation set. Reports
retain costs and scores, not generated answers. This tests decisions from supplied
notes, not extraction accuracy or a full companion conversation. Deterministic
fake-client tests validate scoring, ablations and bounds, not model reasoning.
No new real-model comparison was run for this slice; held-out paraphrases,
repeated runs and end-to-end model extraction/reply evaluation remain open.

The hypothesis extension (23 Oct 2026) uses
[`hypothesis_evidence_l55.json`](../tests/fixtures/hypothesis_evidence_l55.json):
eight regression cases and eight held-out wording variants. Run it only when
local inference resources are available:
`python scripts/evaluate_concept_reasoning.py --suite hypotheses --model <installed-model> --max-calls 32`.
`--split regression|heldout|all` selects the cohort. The baseline is an unscoped
guess/reply judge ablation, not a replay of the old runtime. The guarded arm uses
the production expression and answer adjudicators. Both have a one-call,
160-output-token ceiling per decision; a guard may abstain without a call.
The decision count also bounds execution conservatively, even for zero-call
abstentions. Reports distinguish actual calls, failed calls, missed answers,
unsupported assertions and expression checks. They retain scores and costs,
not model-generated answers.

One exploratory run on 23 Oct with `baytout3/qwen3.5-uncensored:9b` completed
all 32 decisions before further inference was stopped at the user's request.
Baseline: 10/16 correct, five unsupported assertions and one cold-start timeout.
Guarded: 15/16 correct, one unsupported assertion, no missed answers and nine
actual calls. The held-out subset scored 6/8 and 8/8 respectively. These are
small synthetic samples without repetitions or a controlled latency comparison;
the baseline's failed call is not a correct abstention.

The remaining guarded failure treated a fictional scene as testimony despite
an explicit "not me" disclaimer. A subsequent conservative production guard
rejects that passive observation before inference, and a fake-client regression
holds it against a model that would confirm. That follow-up has **not** been
rerun against the real model. Quoted evidence alone still cannot prove entailment.
The CPU accounting/applicability tests and situation-worker regressions cover
L49/L50/L51 contracts; full model extraction-to-reply evaluation, repeated runs
and same-episode support audits remain open. No live memory was repaired.

### Surfacing pressure diagnostics

For a source-linked sample by formation date, run
`python -m scripts.review_concept_cohort --since YYYY-MM-DD --until YYYY-MM-DD --output PATH`.
Use an end timestamp to include a full final day. The default rotates among
subjects, then among kinds and statuses within each subject. Eligible and
sampled subject counts accompany the annotations. Use `--sampling legacy`
with the original dates, limit and seed to reproduce the earlier ordering on
the same snapshot. Keep the report local because it contains original dialogue.
Add `--compare-concepts LEFT RIGHT` to inspect two suspected duplicates,
including concepts outside the formation window. The report counts shared
typed evidence references and references unique to each claim before limiting
source excerpts to eight per group. Read the underlying observations before
deciding whether the labels express different ideas. A cluster representative
identifies an anchor, and its historical membership may be unknown.

To count the original exchanges available behind active and candidate concepts,
run `python -m scripts.review_concept_dialogue --since YYYY-MM-DD --until YYYY-MM-DD`.
The end date is exclusive. This read-only report prints counts by subject and
family, message-query counts and reasons sources were omitted. It follows viable
support sets, including child concepts, and offers up to two intact exchanges per
concept. An adjacent question can clarify an anchored reply. Both belong to the
same exchange. Counts measure availability and can include the same exchange
under different concepts.

Run `python -m scripts.concept_dialogue_replay` for the separate local-Ollama
comparison of summaries alone, summaries with original exchanges appended, and
originals shown in place of linked paraphrases. It uses fictional histories in
disposable databases and prints the proposed labels, rationales, citation checks
and token usage for each arm. These two tools run
on demand, outside the live synthesis worker.

#### Who introduced the format (L95)

The [interaction review](../app/core/concepts/interaction_origin.py)
adds up to three intact, dated exchanges (2,400 characters) to user
communication-style and relationship narrative synthesis when linked
sources are available. The comparison runs in the existing call.
The preceding turn supplies context only. A changed exchange during
generation invalidates the batch. The story proposer keeps its normal
closure and evidence requirements.

The style proposer can distinguish a format suggested by Aiko and accepted
on one occasion from a request initiated by the speaker. Recognized bare
responses alone cannot establish a personal preference. This includes a
one-word answer to her question, whether she offered choices or left it
open. A correction about whose answers should be short matters too.
Direct reported
preferences keep their existing source checks. For a small first-time
batch of notes about one activity, the model can select a literal format.
The worker checks it against both the notes and the speaker's words.
If the selection omits a leading article, the worker can recover it from
the request and check the full phrase against the note. Other missing
modifiers still prevent a match. It needs a stated preference or at least
two requests where the preceding turn did not already offer the same
wording. A repeated request is stored as request history. The narrow
path can abstain on paraphrases, missing context and qualifications.
Other batches retain the normal proposer.

For these new scoped guides the ledger also holds hashes of cited
exchanges. The scope check revalidates the linked messages, including
the preceding context, without storing the dialogue in the concept.
Small changes to the activity verb, article or plural can match when
the full activity is still present in order. A match leaves Aiko free
to choose a different response.

A short planning invitation can also name all the activity's subject
words in a different order. For example, "Any ideas for lunch at our next
picnic?" can match planning picnic lunches. This check is limited to
guides with linked exchanges. The prompt marks the format as optional
and asks for generic places and hypothetical examples.

The synthesis writer checks a proposed user boundary whose only premise is one
memory linked to one user turn. If that turn stands alone and consists entirely
of a recognized third-party quotation or a bare assent, it cannot establish the
user's own request. A paired exchange, an explicit endorsement or additional
evidence can still go through the ordinary family checks. For a new aspiration,
several cited memories known to come exclusively from the same message occupy
one slot toward the existing minimum chain length. Notes of unknown origin
retain their slots. Both checks run within normal synthesis without inference.
The user-boundary proposer distinguishes a person's plan, a request for this
occasion and a reusable guide. When its rationale cites numbered sources,
the proposed evidence must include them, including on reinforcement. A sole
verified user source that explicitly limits a pause to one occasion also
prevents that pause becoming a standing guide at write time.

The same bounded exchange reader now gives the user boundary proposer
the original wording in place of up to three linked summaries. It rechecks
those exchanges after generation. A narrow first-person action check
also runs during cited memory admission. A new guide grounded in a single
short scoped request can retain the speaker's literal words. Explicit
named retractions can block a new inverse rule. These checks do not
rewrite earlier memories or automatically retire earlier concepts.

The narrative proposer traces the opening and outcome to their stories before
naming an arc. A person comparing two works can supply a narrative of their
own. In viewing and reading clusters, named casts and works that share no
source anchor are offered separately. A source comparison can link them.
When the notes have multiple disconnected stories, unnamed beats keep their
own group. Source IDs must belong to the offered chain, including on
reinforcement. The ordinary minimum length and closure checks still apply.
The aspiration proposer asks for the specific change in practice in its
rationale. A reported start can count as a step even when the speaker also
explains its purpose or asks for help. Claims of proficiency require evidence
for the level claimed. Both the label and rationale should name the change the
evidence supports. Less help can show increasing independence. A change in task
difficulty needs a reported comparison or a concrete difference in demands.
A first independent success can support a direction toward doing the activity
alone. A claim of growing proficiency needs evidence about the quality and
consistency of performance within the activity named. A stated desire for
fluency can still be recorded as an aim.

User-boundary synthesis distinguishes the speaker reporting a request from the
person who wants that treatment. Aiko can learn the preference when the speaker
also adopts it. The proposer is asked to cite the adoption or later correction
alongside the earlier note when both establish the rule. A single linked user
turn consisting of an indirect request and an explicit quotation attribution
can also be refused by the writer, including when a preceding turn is present.
The source checks still apply to every cited memory.

For a short direct request followed by an explicit scope clarification, synthesis
can offer the two notes as a pair. It checks full-turn citations against the
original user messages in the same conversation. They must be adjacent or
separated by a short scope question. When the proposer chooses this pair as the
whole basis of a boundary, the writer rechecks the receipts and attributes the
two quotations in order. This preserves who initiates, who responds and what
the exception allows. Relative-time text and partial receipts use the ordinary
proposer. An existing boundary with different wording goes through reconsideration
if this pair would otherwise reinforce it.

Use `python -m scripts.concept_worker_reasoning_replay --grounding` to inspect
the proposed and stored boundaries for fictional reports, adoptions and
corrections. The exit status checks completion, storage and required memory
edges. The initiative cases also verify the original request and clarification
in the stored label. Read the other labels and rationales for semantic fit.

Use `python -m scripts.concept_dialogue_replay --review` to test the separate
speaker and scope reviewer on fixed fictional claims. Use `--review-generated`
to check the actual labels and rationales from the memory-based proposers.
The reviewer reads the source wording for a user boundary or a three-step user
aspiration. It checks the speaker, linked turn, cited restrictions and current
source revisions. For an aspiration the first local call reads the original
exchanges without seeing the proposed label or rationale. It classifies each
numbered clause so a speaker can report an action and ask for help in one turn.
When all three exchanges supply a possible action, a second call checks whether
those specific actions support the exact proposed wording, including the
rationale. An accepted step records its position in the original speaker turn.
For an otherwise supported aspiration, two short readings check comparative
wording. One sees only the original dialogue and assesses added difficulty,
independence and evidence of consistent performance. The other sees only the
proposed text and extracts its exact words for those claims and for any stated
level of performance. An unsupported comparison can occur in the label or
rationale. When the proposal claims proficiency, its scope is checked against
the reported performances. An explicitly stated aim is checked against what
the speaker wanted. A phrase absent from both the label and rationale is a
review error. All calls share the original
768-token output allowance. This reviewer runs on demand in replay. Ordinary
synthesis uses its existing call and dependency records.
Add `--case practice` for pottery or `--case solo sightreading` for the
contrast between a first independent performance and reliable sight-reading.

The concept trace includes `selection_pressure`: chosen/pinned counts, estimated
tokens and drops for relevance, item caps and shared token budget per lane.
`rendering_clipped` distinguishes final text clipping from selection pressure.
For each chosen concept or hypothesis, `line_visibility` records whether its
whole bullet survived (`full`), a fragment survived (`partial`), or it was
`omitted`. The `surfaced` list contains complete bullets. A cut bullet alone
earns no exposure in the concept outcome ledger, starts no habituation cooldown
and claims no later cue. A complete, independently rendered understanding arc
can also account for an exposure. These records describe prompt contents;
evaluating what Aiko said still requires the reply.
Measure repeated high-quality omissions before enlarging caps; relevance misses,
redundancy and estimator errors need different remedies. The latest live snapshot
was about 18.4k system tokens with about 4k in the combined retrieval tier; it
did not establish concept-cap starvation. Budgets remain unchanged. The live
independence drill-down encountered a mixed-version SupportLedger after source
edits; restart is needed for a consistent post-deployment audit.

### Commitments for one occasion (L50)

Before admitting a pinned or relevant concept to the conversational
budget, [commitment scope](../app/core/concepts/commitment_scope.py)
checks recognizable plans and promises. With a single ISO date, "until"
and "before" exclude the endpoint. "On", "by" and "through" expire after
it. A moving day such as "tonight" needs a same-local-day original message
from the right speaker and owner with the matching action and day. A plan
can't renew a promise. A matching explicit withdrawal from that speaker
can retire it, even on a negative edge. The latest matching declaration
wins, using message ID to break timestamp ties. This check follows at
most twelve direct evidence edges, including memory references to original
messages. It doesn't search
the archive or use concept creation or reinforcement time as the event date.

The current statement appears separately from a ritual, with its speaker
identified in the heading. Boundaries keep
their existing handling. Unsupported wording, including a paraphrase or a
renewal available only through cluster membership, can be withheld.
No history is deleted. This check applies to the conversational concept
block. The shadow experiment still measures its own age heuristic.

### Context-scoped styles (L50 pilot, 8 Oct 2026)

Communication-style proposals can carry explicit applicability alongside their
label, without a new kind or schema migration. The pilot recognizes `learning`,
`troubleshooting` and `casual`; it does not infer an unlimited situation taxonomy.
Casual also recognizes explicit everyday phrasing: "just chatting", "just
talking", "catching up", "hanging out", "everyday discussion", and relaxed or
light-hearted chat/conversation. The same vocabulary validates cited scope spans
and reads the fresh situation frame. Bare "chat", greetings and a generic topic
discussion do not establish casual context by themselves; mixed learning/casual
signals remain ambiguous. Ended/negated casual turns cannot inherit the frame.

The user-style worker can use ordinary `preference` memories as direct anchors.
The memory must carry a current reported receipt from the user, and the original
exchange must be an assertion in that user's conversation. A proposal using
these anchors needs a positive context from each cited preference. The cited
scope, exceptions and correction wording must appear in the original receipt
as well as the note. A preference can serve as a direct anchor even when it also
represents a topic cluster. The ordinary synthesis and lifecycle schedules apply.
Each context/exception cites an offered, also-cited memory ID and an exact span
of at most 160 characters. At most three contexts and three exceptions are
accepted. Recognizable quotation, hypothetical and role-play framing is rejected;
an exception span cannot be relabeled as a positive scope. Cluster-only and
legacy lines remain unqualified, never guessed into one of these contexts.

The collector can preserve a personal preference as a named quotation. Only
its exact attribution of a complete, direct report can pass the quotation
check. The speaker, session, message ID, original words and revision must
match the extractor receipt. The original turn still goes through the checks
for quotation, role-play and hypothetical framing. A quoted character's
request cannot become the speaker's own instruction this way.

For short communication preferences with a single named activity, the
proposer can choose the report by ID or pass. This works with an activity
before or after the preference and with enduring preference notes. The
writer preserves the original words and cited activity even when the model
selects one such report through the longer proposal format in a mixed batch.
More complex reports still require explicit evidence and scope checks.

A direct report can also name an exception to a delivery preference. The
short form retains the exception as a separate cited qualifier even if the
proposer tries to replace the general rule. An exception leaves the desired
alternative unspecified. Aiko can still use the general preference elsewhere.

During chat selection, matching complete reports about the same delivery
and activity share one slot. If the current activity includes a stated
exception, both versions stay out of delivery guidance. This works when
both versions reach selection together. A verified link to the original
also protects it while the later memory awaits synthesis or promotion.
The selector checks up to eight incoming links per distinct eligible note
through the existing index. It accepts a current counterexample or context
link only with the same explicit style and activity, an owned message and
a named exception. Editing or deleting that source removes its effect.
One incident, another activity or a different delivery preference cannot
create a standing exception this way. The check adds no model call or new
memory write. A matching style is framed as optional delivery guidance so
the reply can address the actual message.

An unconfirmed user concept yields for one turn when a direct contrast
clarifies the same subject. This filter runs before the open-question
budget. It leaves the candidate, its evidence, unrelated ideas and
Aiko's own perspective intact. An unexpected choice alone does not remove
the hypothesis or prompt a request for justification.

For direct questions about what can be learned from the immediate exchange,
the [personal reading](../app/core/conversation/personal_expectations.py)
checks up to ten recent messages. It can identify constrained choices,
brief replies to open questions and a stated obstacle. A question about a
recent request can recover the user's actual wording and distinguish a
thank-you from a scoped instruction. These narrow answers use the existing
practical reply path. Ordinary reactions and suggestions remain generative.
There is no new background worker, recall call or change of belief from
this turn-local check.

The cold `kv_meta` record `concept.applicability:<id>` retains the qualifiers,
their `observed_at` (memory event time, unknown when absent) and
`source_recorded_at` (memory creation time). Observation/record time is **not**
validity time. Optional `validity.from` / `until` require exact absolute dates
in a cited `from`/`since` or `until`/`before` span; start is inclusive and end
exclusive on the local calendar through `timephrase.now()`. Reinforcement does
not extend validity or overwrite the admission snapshot. Records are bounded
per claim, not a globally fixed-size archive; they include short private spans
and are not content-free diagnostics.

Before T3 flex/activation selection, explicit current-turn context takes
precedence over the fresh, active, world-compatible situation frame's
`shared_activity`. An ended/negated, quoted or hypothetical turn cannot inherit
a stale context. No concept label establishes what is happening now. A unique
matching context permits a style with its existing confidence hedge; exceptions,
other contexts, expiry and effective supersession exclude it before it spends a
budget slot. Unknown/ambiguous contexts retain conditional readings, explicitly
not current rules. Legacy/unqualified applicability is labeled unverified. These
readings still compete within the existing caps; there is no guarantee every
alternative fits the prompt. Qualifier text is included in item cost estimates.
Applicability is an eligibility/framing check, not a ranking bonus; matching
styles still compete on the existing relevance scores and budgets. Other concept
kinds are unaffected by this style-specific filter.
The trace's `applicability` records context names and per-ID decisions, not quotes.

Different scopes cannot cosine-reinforce or consolidate into each other. A
source-cited scope difference supplies the existing near-neighbor distinction
check rather than weakening its cosine thresholds. Scoped labels are not
automatically relabeled by drift. An explicit correction names `supersedes_id`,
a same-context correction span and the new preference; a learning correction
cannot replace a troubleshooting claim. The old label, evidence, lifecycle
status and history remain intact, with a cold successor reference rather than a
reasoning-failure event. A future `validity.from` keeps the earlier style usable
until that start date. Ordinary contradiction probes for scoped styles consider
only uniquely matching source contexts; unknown/cross-context/nonassertion
memories cannot trigger that penalty.
Scoped user style candidates stay out of conversational hypotheses and
background confirmation questions. They enter the delivery guidance when the
lifecycle promotes them and the context qualifies.

Concept recall by query checks scope dates, supersession and qualifier sources
before ranking is clipped to a result. Related links use the same scope check.
Exact-ID inspection still returns historical records with `applicability_state`
and `applicability_sources_valid`. A live scope is `unknown_context` on recall
because a lookup does not establish which context is active in the conversation.

When a scoped user concept explicitly replaces an earlier request in the same
context, `recall_concept` can follow the link back from the current concept.
The proposer sees candidate IDs beside each request and a reminder to link a
replacement when change language and same-activity candidates coincide.
The tool description suggests the activity name for questions about the
original request. The model still decides whether to look it up.
Its `previous_request` field pairs the original user message with the correction,
including message IDs, timestamps and supporting memory revisions. Each side
needs its own surviving source. A missing source, competing predecessors or a
longer chain leaves the original request unresolved. For a question solely
about that unresolved request, the reply can ask what the user originally wanted.
Questions about the current plan still have access to the current evidence.
This lookup adds no history to the always-on concept prompt.

The communication-style synthesizer can learn a short, explicit request for a
named activity directly from a reported preference. It can select the new
memory and, for a change, identify the earlier concept it replaces. The writer
checks the original user message, its revision, the activity and the evidence
of a change. The concept quotes the request so that the action and speaker
survive paraphrasing. Two similar instructions for different activities can
coexist. Partial quotes, multi-clause conditions and dated rules still use
the proposer's usual evidence and applicability checks. Memory deduplication
also preserves a distinct reported correction when the two notes sound alike.

If the user revises a request before extraction runs, the extractor can keep
one preference with two dated user-message receipts. The first message names
the activity. The second explicitly changes the instruction and can leave the
activity implicit. A brief acknowledgment or a direct restatement from Aiko
can come between them. If a preference proposal quotes just one of these
requests in full, the collector can recover the other from the same
visible batch. It verifies both user messages and discards the proposed
paraphrase. A partial citation or a turn beyond the prompt budget cannot
complete the pair. The synthesizer can learn the revised instruction, and
concept recall can quote what the user originally wanted and what they asked
for instead. Both receipts refer to the same memory and can be verified
independently against the transcript. A question that introduces another plan,
a different activity, or an additive request leaves this link unset.

For two adjacent requests that explicitly add to each other, the tool
can return `separate_requests` alongside a single concept. Both need
independently stored preferences, one activity, the same owner and chat,
and matching messages. The second can be among the 16 most recent
preferences matching the activity. This is historical evidence of two
requests. It establishes neither completion nor a new standing rule. When a
concept lookup finds no match, its result tells Aiko she can search the
original messages with ordinary recall.

Tests cover admission, actual budget selection/rendering, consolidation refusal,
drift preservation, lifecycle detector wiring, explicit correction, future start
and expiry, and eight deterministic corpus contrasts. They are not model-level
proof that Aiko always follows the prompt. The English lexical pilot can reject
legitimate quoted notes and cannot recover framing erased by an earlier memory
summary. Exact spans establish provenance, not general semantic entailment.
Arbitrary contexts, episode-level qualifiers, bitemporal queries, old-record
backfill, scoped revival adjudication and live response-quality measurement
remain open. No promotion bar, source ceiling or surfacing budget is raised.

### Bounded troubleshooting working model (L51 pilot, 15 Oct 2026)

The existing `ConversationWorkingSet` now carries a goal/question, up to three
facts and three explicit user constraints, two tentative hypotheses, one
interpretation, one unresolved premise, one proposed check and one later
user-reported result. Each note is at most 160 characters with 1-3 supplied
message IDs; the shared top-level evidence list still has at most eight IDs.
Constraints and results must cite a user message. Every result citation must be
later than every check citation; the result is not proof Aiko executed anything.

There is still one situation row per session, not a second task store. Optional
fields default empty when restoring older rows. One `suspended` working set can
survive an explicit interruption; it neither renders its old situation summary
nor supplies recall demand. A paused `keep` makes the old situation uncertain.
The observer resupplies notes when it resumes work. A replacement is whole-record,
so corrections can remove dependent interpretations and hypotheses. A reported
causal comparison can survive an explicit topic change in the existing suspended
slot when the observer supplies no competing working set and its sources fit the
evidence budget. The fallback checks the original result age (six hours), source
revisions and intervening turns. Explicit completion or cancellation clears it.

On a named return such as “Back to the desk microphone clicks,” the first reply
can already use the suspended comparison. A simple request for the better-fitting
explanation recaps the recorded result directly. Corrections use ordinary chat
with the prior predictions and the latest report. A similarly named problem
receives no result from that comparison. This path requires an identifiable
subject in the original question.

Before the existing observer call, cited messages are reloaded from the same
session, without increasing its transcript cap (default 14). At least two recent
slots remain; an unusually small configured window can omit older citations,
which cannot validate a new extraction. Missing/cross-session IDs are not offered.
Changed/deleted in-flight transcript rows discard the extraction. Existing
cadence, output cap (1536 plus the existing optional shadow allowance), request
timeout, world compatibility and staleness checks remain. A greeting adds no new
reasoning call. Longer prompts can still affect latency; no live cost claim is made.

Rendering extends the existing T6 `conversation_situation_block`: it is evidence
context, not a new stance offer, action request or permission to speak. Hypotheses
stay explicitly tentative. The worker has no memory/concept writer and this
record is not automatically admitted to either store. Citation and ordering
checks are structural, not semantic entailment. Pausing/resuming, attribution and
disconfirmation still depend on model extraction. The latest user turn overrides
earlier notes; there is no model-level guarantee of obeying that instruction.
The next assembly rechecks persisted working-set evidence before using it. A
server-generated fingerprint binds a saved working set to the messages cited in
its extraction. If a cited row changes or disappears, the situation is withheld
from the prompt, recall demand and the next observer's previous-state context.
Edits to uncited messages leave the working set usable. A fresh extraction can
rebuild the situation from current evidence. Older rows without a fingerprint
remain unverified until rebuilt. General dependency and deletion propagation
remains L52 work.

### Comparing troubleshooting explanations (L53)

For an explicit two-cause troubleshooting question, the RS8 pilot lets
Aiko choose one comparison or explain the limits of the evidence. It
covers slow file previews (transfer versus rendering) and noise on calls
(microphone input versus the app). She can compare a downloaded copy
offline or check the transfer alone. For noise she can suggest a local
recording or a known good spare on the same call. The menu excludes
recognized unavailable methods. An evidence-only request gets no menu.

For a visible symptom with two named drawing materials or digital inputs,
Aiko can invent the sample and choose which input to swap. For example,
she might suggest drawing one line with the same pen on different paper.
The question always asks whether the symptom **persists**. Persistence
favors the unchanged input and disappearance favors the replaced one.
Neither establishes causation. A named input the user wants to keep is
excluded from the choice. A declined or invalid proposal leaves both open.

For other short questions naming two causes, Aiko can compare past examples.
She chooses which factor differed and a third detail worth matching. For
example, she might ask about two loads washed on the same cycle with
different detergents but similar water hardness. She can decline. A single
observation alone gets no new task. Parallel descriptions that differ in
one word, such as chair height and desk height, can go straight to Aiko
for judgment. If one description contains the other or they share a key
word without that parallel structure, she asks what distinguishes them.
The comparison only suggests which explanation fits better. Other differences
between examples or an interaction between factors can still matter.

This uses the existing turn-local reply guidance and opinion reading.
Each option keeps its question, predicted outcomes and direction together.
When the exact offered reply follows its source question, the situation
worker can bind both predictions to that assistant message. Only a later
user report can supply a result. For generated samples, the reply and
observer share a narrow reader for complete reports of the swap and the
symptom. Other wording still goes through the comparison readers. Changing
both inputs or the detail meant to stay similar can make the observation
inconclusive. Nothing runs on the user's device. Other
subjects and unrecognized phrasing continue through ordinary conversation.

For explicit two-way tests, the observer binds the user's causal question, the
yes/no test and both predictions to their original dialogue. Either speaker may
propose the test. When two “would” predictions and both “if yes / if no” steps
are present, the same observer call identifies the hypothesis predicting yes.
An unanswered check therefore has a direction before any outcome arrives.
On the proposal turn, Aiko can ask the user to try the check and report what
they observe. The predicted outcomes stay conditional. When the user reports
what happened, Aiko can explain which prediction fits under those conditions.
For a short report tied to a current, source-verified comparison, the chat
model matches the observation to the original pair of predicted outcomes.
Chat and voice receive the observation and a tentative conclusion naming both
causes. A changed setup can leave the test inconclusive. On a named correction
the comparison uses the replacement observation. A separate request for help
or an unrecognized model answer goes through ordinary chat.
When the speaker reports two actual trials, the readers compare each outcome
with the same predictions. Two descriptions of a quick result can agree. A
quick and a slow result on the same check leave the cause open. For explicit
elapsed-time reports the reply and observer share the same interpretation.
When the same message ends with a short question asking what the result
means, both the reply and the situation worker use just the observation.
The source ID still points to the full message. Questions about repairs or
next steps stay in ordinary chat.
Other forms continue through the general situation extractor.

A later user report is assessed against those frozen predictions. A corrected
report replaces the result and has its own message receipt. A stated change
from the required input can leave the result inconclusive. If the check names
the same item and the person reports testing a different one, the worker
keeps that observation with its source message and leaves both causes open.
A later test of the original item can supply the missing evidence. A plain topic
change can suspend the signed comparison even if the new observer notes fail
validation. When a second task takes focus, the same session row can hold one
earlier tested comparison. It retains the original question, predictions and
latest user result with their own message IDs and revision. An explicit return
such as “Back to the press prints” selects a unique matching question. Aiko
can then use or correct that result and park the other tested problem in turn.
Parked evidence stays out of ordinary prompts and is checked for edits and age
when selected. A shared subject that matches both problems cannot select one.

An optional causal comparison reuses the working set's two tentative
hypotheses and one yes/no decision check. The observer records which
hypothesis predicts yes and one condition for each prediction. The comparison
must be recorded before the answer is known. The next observation can assess
it only for the same goal, hypotheses and check, with the original predictions
and conditions intact.

An unambiguous later check result must cite only user messages and apply
under both recorded conditions. The renderer marks the mismatched explanation
as weakened and keeps the matching one tentative. An inconclusive result
leaves both open. A newer applicable correction can reverse the assessment.
Edited or deleted sources withhold the working set through the existing
revision check. The existing decision policy still controls recall and
question guidance. The comparison adds no observer call, persistent memory
or concept write. Result interpretation and condition applicability still
depend on the observer. Synthetic cases verify how the stored comparison
changes the prompt.

### Troubleshooting decision checks (L54)

On an advice turn, Aiko uses the user's stated criterion and recent dialogue
to decide whether one missing fact could change her recommendation. When the
user wants a way back from overwriting their work, she can ask whether a
verified copy of this version exists. The following turn uses the answer.
A correction that the backup belongs to another item calls for reconsidering
the advice.

People also weigh options aloud without asking for advice. If the speaker
compares possibilities and one of their last three messages mentions a
condition, Aiko can read that exchange through the existing conversational
reasoning path. The earlier messages keep their original speakers and order.
The model decides whether a condition matters for this person and this option.
Once the speaker says they have chosen, Aiko can respond to the detail that
interests them now. The reading uses the current reply budget and recent
dialogue. It requires no background worker, recall request or saved concept.

For an explicit two-way count rule, the [choice check](../app/core/conversation/choice_evidence.py)
compares both ends of a reported range with the inclusive cutoff. It uses
the current request or the preceding user message. When the whole range
is written in words, counts from zero through twenty are recognized. If it
selects one option, Aiko can recommend it without asking for an exact count.
If the range crosses the cutoff or the count uses a different unit, the
checked question asks only which side applies. A short answer binds to the
matching question and rule in the immediately preceding exchange. A yes
or no settles the choice without supplying a number. When the speaker
cannot tell yet, Aiko can describe both branches and stop. Broader
expressions and qualified choices stay with the conversational guidance.

For a named choice with an expressed preference, the normal turn can read the
requirement from the conversation and compare the options in one model call.
An assurance that either works can settle the choice without asking for the
exact cutoff. For two explicitly stated arrivals or ready times and a matching
by-time for the same occasion, simple clock arithmetic checks which readings
qualify. When Aiko cites that cutoff, the reply can report the sole qualifying
time directly. Date changes, ambiguous periods and revised cutoffs stay with
the conversational reader.

The existing observer can attach two proposed next steps to one yes/no
troubleshooting question. An answer can point to a cited user fact or a later
user-reported check result. A newer result takes precedence over a binding to
an earlier fact. The read path uses available results first. Equal proposed
steps let the reply proceed directly. A material missing answer can use the
existing recall gate or one focused question. Recall uses its existing tool
budget. Question guidance honors the question-balance gate and checks for the
same wording in the eight most recent messages.

When Aiko has already proposed a test with explicit "if yes" and "if no"
steps, the [decision reader](../app/core/conversation/decision_offer.py)
can keep the original steps and their direction. It looks at up to four
recent messages. With several proposals and no report, it can select the
only one whose answers lead to different steps. An ambiguous choice, a
correction or an existing causal comparison stays with the other readers.

The same observer call judges relevance and whether the user supplied an
answer, referred to an earlier one or is waiting. The user's question,
Aiko's proposal and any later report retain separate source IDs. A report
that the same symptom stopped under the same conditions can answer a
persistence check in the negative. A pending check can wait.

When a check suggests a next step, the reply can connect it to what changed
or stayed the same. Finding the observation in an earlier exchange gives it
the same weight as hearing it directly. The suggested check remains a lead
until there is separate evidence of the cause. An empty lookup leaves the
alternatives conditional. These choices use the existing situation block
and call budget. They add no automatic search.

### Persisted feature audit (15 Oct 2026)

The live MCP endpoint was unavailable. The audit used SQLite URI `mode=ro` plus
`PRAGMA query_only=ON`, and a read transaction for provenance/eligibility aggregates.
No writable app stores, model calls, test messages, worker forcing or backfill
were used. Only counts and structural categories are recorded here.

| Surface | Observation | Interpretation |
| --- | --- | --- |
| L49 frozen provenance | 11,319 receipts covering 1,620 of 12,299 concepts; 2,461 receipts contain capture issues | New capture is present. Legacy rows were not backfilled. Edge/node/manifest limits and missing ancestors remain explicit unknowns. Repeated ancestor issue counts are not unique failures. |
| L50 applicability | One stored scoped style, for troubleshooting | Too little coverage to establish correct contextual selection, correction retention or casual/learning behavior in real replies. |
| L33 eligibility | 79 outcomes: 66 excluded by method, one missing required provenance, 12 not contradictions; no eligible outcome or persisted introspection state | Lack of reflection output is consistent with the gates, not evidence of useful or broken reflection. No historical provenance was invented. |
| Reconsideration | 52 pending receipts: 29 unattempted, 9 with one attempt, 14 with two | Prior retries are recorded. This snapshot alone does not establish current throughput, fairness or verdict accuracy. |
| Disproof review | 48 latest receipts, 7 pending; outcomes include 25 invalidated and 15 resolved | Receipts are observable, but model verdict truth and subsequent behavior were not adjudicated. Missing outcome fields are not successful reviews. |

Frozen-manifest aggregation is not a replay of the bounded current resolver:
captured ancestry repeats and source deletion must still be checked on its live
read path. Coverage and activity are not causal-independence or quality scores.
The next useful audit is matched post-restart source/response sampling, including
capture-limit cases, not higher budgets. Loaded-code consistency, live selection
pressure, current worker scheduling and response quality remain unverified.

## The role axis: `anchor` / `guide` / `generative`

Every `ConceptKind` carries a `role` alongside its `importance` prior. The
axis exists because ranking concepts by strength converges on the kinds
that *constrain* Aiko — `boundary` (importance 0.9) and `value` (0.85) sit
at the top of the ladder — and a selection made entirely of those can
restate what she already holds but never reach past it. Naming the
distinction is what lets a mechanism act on it.

| role | what it carries | kinds |
| --- | --- | --- |
| `anchor` | what is true; stable ground | `identity`, `narrative`, `generalization`, `affective`, `ritual` |
| `guide` | what constrains action | `value`, `boundary`, `conduct`, `communication_style` |
| `generative` | what could move | `taste`, `pursuit`, `aspiration`, `tension` |

`kinds_by_role(role)` is the plug-in seam, mirroring `core_lane_kinds()`:
a new kind joins the balance mechanisms by declaring a role, with no
mechanism-side change.

## Diets: what one consumer gets to think with

A consumer declares a [`ConceptDiet`](../app/core/concepts/concept_diets.py)
once and reads `for_consumer(name)`. Before diets, a worker read concepts in
one of three ways — a single hardcoded `kind=`, every kind at once, or not
at all — and none of the three was a decision about what that worker needs
to *understand*, nor measurable: worker prompts have no input-token
accounting, so "read the concept layer" quietly meant "read all of it" as
the store grew.

```python
register_diet(ConceptDiet(
    consumer="belief_inference",
    kinds=("identity", "value", "affective", "taste", "aspiration"),
    subject="user",
    weight=1.0,
    rationale="...",
))
```

Four properties, each doing work a filter tuple wouldn't:

- **Budgeted.** `weight` scales a global allowance derived from the
  *worker* context window (`concept_diet_token_fraction` capped by
  `concept_diet_max_tokens`, floored by `concept_diet_min_tokens`), so a
  reflection pass can be given more room than a one-line cue worker
  without either being able to grow without bound. The window is resolved
  once inside `concept_view_from(host)`, so no call site knows about it.
- **Ranked by `importance x confidence`, within a kind.** Confidence alone
  buries the belief that matters more than it is established — the
  "attention gap" the L22 quality report already tracks. Because
  `importance` is a per-kind prior lifted by affect charge, the prior is
  constant *inside* a bucket, so the axis reorders purely on charge: the
  tastes she feels something about lead the ones she doesn't.
- **Balanced across kinds.** The draw is round-robin, which is what stops
  the previous property becoming the very problem it solves — a global sort
  on `importance x confidence` would return boundaries and values until the
  budget ran out, which is *worse* than confidence-only ranking because it
  would be more confident about being closed. A tight budget therefore
  trims every declared kind evenly instead of dropping the generative ones.
- **Never all rails.** A diet naming any `guide` kind must also name at
  least one `generative` kind — a registry invariant (`diet_problems` /
  `registry_problems`), not a convention, because the failure it prevents
  is silent: a cue worker fed boundaries and values produces cues that keep
  her exactly as she is, and nothing about that looks like a bug from the
  outside. The invariant is deliberately one-directional; a generative-only
  diet needs no guide, since a worker that reads only what could move is
  open by construction.

**The exclusion principle.** *Producers* of concepts do not get diets.
Feeding `ConceptSynthesisWorker` or `HypothesisProposerWorker` the existing
concept set lets the layer confirm itself — new concepts proposed in the
shape of the old ones. Their direct reads for novelty and dedupe answer a
different question ("does this already exist?") and stay as they are.
Workers that produce something *else* — cues, goals, beliefs, wants — are
ordinary consumers and do get diets.

## Openness on the brain line

Diets govern what workers read. Two further mechanisms govern the two
surfaces that reach the chat prompt itself, each of which narrowed her for
a different reason.

**The pinned core lane was structurally closed.** `core_lane_kinds()`
returns only `core_always_on` kinds — `identity`, `value`, `boundary`,
`generalization`: two anchors and two guides, zero generative kinds. With a
core cap of 15, up to 15 concepts were pinned into *every* turn and not one
of them *could* be an aspiration, taste, pursuit or tension. No amount of
tuning reached this. `core_lane(..., openness_slots=)` reserves slots for
the strongest generative-role concepts drawn from kinds that are otherwise
ineligible for the lane (`concept_core_openness_slots`, default 2), gated on
`concept_core_openness_min_confidence` (0.5) so a half-formed aspiration is
not pinned forever. An unfilled reserve falls back to the normal lane, so
nothing is wasted. Reserved picks use the same banded rank and `concept_id`
tiebreak as the rest of the lane, because the lane sits in a
cache-prefix-sensitive tier: the selection moves only when the underlying
concept moves.

Measuring the reserve on a real graph (L28m) corrected three things about
*how* it draws, none of which showed up in the unit tests: it rotates kinds
before subjects (two `aspiration` subject buckets were taking every slot, so
no other generative kind was reachable), it skips kinds that cannot hold a
pin, and it takes the caller's habituation read through `openness_rest` so
the pinned generative concept rests and rotates like everything else on the
lane.

Two registry flags decide eligibility, and they answer different questions.
`static_render = False` means the kind cannot render in this block at all, so
a slot spent on it is spent on nothing; no kind sets it today.
`pinnable = False` means the kind renders but must earn its place against the
live turn — `tension` is the case, since a friction pinned into every turn is
the nagging L12's cooldown exists to prevent (H10).

**The per-turn flex lane was tilted, not closed.** Generative kinds can
reach it, but `surface_score` ends in `boosted * habituation *
importance_factor(...)`, which at the default `concept_importance_strength`
of 0.4 is ~1.16 for `boundary` against ~0.92 for `taste` — a 26 percent head
start on every comparison, only partly offset by habituation and only for
concepts shown recently. `concept_flex_generative_floor` (default 1) adds a
*floor* rather than a reweight: after the ranked pick, if the selection
contains no generative concept and at least one generative candidate cleared
the relevance floor, the weakest selected **guide** is swapped for the
strongest generative one. A floor for the same reason `importance_factor` is
a modulator rather than a summed term — it leaves the blend and its single
tuning knob intact and fires only in the one case that matters, a turn where
the tilt shut generative kinds out entirely. Lowering
`concept_importance_strength` instead would buy the same diversity by
weakening stakes everywhere, including where high stakes should win. The
swap never targets an `anchor`: losing a boundary from one turn is
recoverable, losing the identity concept that says who she is talking to is
not.

**Measurement.** Both lanes report a role mix (anchor / guide / generative
counts, `constraint_ratio = guide / (guide + generative)`, and whether the
floor fired) on the concept trace, and the L22 report in
[`concept_quality.py`](../app/core/concepts/concept_quality.py) carries a
store-wide `roles` section. A floor that fires most turns is itself the
finding: it means the tilt is shutting generative kinds out as a rule rather
than an exception. This is not habituation — habituation fights *repetition*
of one concept, this fights *composition* skew across kinds.

## Routing: `surfacing_targets` is authoritative

A kind declares **where it surfaces**, and consumers ask **which kinds feed
me** — neither branches on kind names. In
[`concept_kinds.py`](../app/core/concepts/concept_kinds.py):

- `ConceptKind.surfacing_targets: dict[str, str]` maps `subject -> target`
  (with a `"*"` wildcard); `surfacing_target` is the subject-agnostic
  fallback. The same kind can feed different consumers per subject — e.g.
  `identity` (and `value`, L10) feed `profile_block` for `subject=user`.
  `subject=aiko` concepts have **no named for_target block** — they surface
  every turn through the T3 `relevant_context` path (core lane + relevance),
  so they carry no `surfacing_targets` entry. Since L11, `subject=aiko`
  concepts are mined in one combined pass over her aiko-dominant self-themes
  (clusters) **and** her self-memories, so they ground on `cluster` evidence
  like the user's concepts (`evidence_labels` resolves aiko cluster reps via
  the shared cluster-label map) — the `src_types=("cluster","concept")`
  grounding filter now renders real "…keeps surfacing around X/Y" for them;
  their `memory` evidence still counts toward confidence/promotion but is
  intentionally kept out of the trimmed grounding clause.
- `affective` concepts (L13, both subjects) are the same story: they carry
  **no** `surfacing_targets`, so they surface only via the T3 `relevant_context`
  relevance path (they are **not** in the always-on core lane — tone guidance
  should appear when the turn's topic matches, not every turn). They ground on
  `cluster` evidence (topic reps annotated with the per-cluster affect map),
  plus — for `subject=aiko` — her affect-stamped self-memories; the affect
  *direction* lives in the concept label/rationale, not on the edges.
- `ritual` concepts (L7, `subject=relationship`) are the same story: they carry
  **no** `surfacing_targets`, so they surface only via the T3 `relevant_context`
  relevance path (not the always-on core lane — a ritual should colour the turn
  when the shared pattern is touched, not every turn). Their evidence is the
  constituent `shared_moment` memories (`memory` edges) grouped by single-link
  cosine ([`ritual_grouping`](../app/core/concepts/ritual_grouping.py)); the
  recurrence lives in the grouping, not on the edges, and rendering routes
  `family="ritual"` through `_concept_ritual_header`.
- `narrative` concepts (L8, `subject=user` **and** `aiko`; L29a adds
  `relationship`) are the same story:
  **no** `surfacing_targets`, so they surface only via the T3 `relevant_context`
  relevance path (an arc should be called back to when the turn touches it, not
  pinned every turn). They are the first **`sequence`**-evidence kind — evidence
  is an *ordered* chain of `memory` edges carrying `ordinal` (0..n, temporal
  order), so `evidence_of` / `ConceptView` grounding returns the beats in order;
  the chain is derived from the candidate's `event_time` ordering at synthesis
  time. Rendering routes `family="narrative"` through `_concept_narrative_header`
  (first-person for aiko, third-person plural for `relationship`). A narrative is
  a *closed* arc, not a rolling recency digest (that stays the conversation
  summary's job). **L29a** adds the `relationship` subject — a closed joint
  project whose beats are `shared_moment` rows, cut into episodes by topical
  coherence *and* temporal contiguity rather than sourced from topic clusters
  (`"shared_arc"` population). The meta-narrative over other concepts stays
  deferred as backlog L29b.
- `aspiration` concepts (L14, `subject=user` **and** `aiko`) are the open-ended
  sibling of narrative — the second **`sequence`** kind (same `ordinal` chain,
  same relevance-only surfacing, **no** `surfacing_targets`), naming a
  *direction* someone is moving in rather than a closed arc. Rendering routes
  `family="aspiration"` through `_concept_aspiration_header` (momentum framing,
  first-person for aiko). Beyond the T3 relevance path they also feed a
  **proactive momentum ring**: [`AspirationMomentumWorker`](../app/core/proactive/aspiration_momentum_worker.py)
  reads active aspirations through `ConceptView` (the L24 contract — never the
  store directly), and — staleness-driven — drafts a private check-in cue into
  the `aiko.aspiration_momentum` kv ring; `_render_aspiration_momentum_block`
  surfaces it as a watermark-gated T6 hint the chat model phrases in-context.
- `boundary` concepts (L18, `subject=user` **and** `aiko`) are the
  behaviour-*gating* kind — soft, guiding lines, never refusals ("go gentler
  about his work"; first-person "I won't fake agreement just to please him").
  They are the first kind mined from a **hybrid of topic clusters + explicit
  remembered anchors** (`self_tagged` about the user / `self`+`reflection`+`diary`
  about her), and a **single deliberate anchor can seed one** — the proposer's
  composition rule (`>= 1` anchor OR `>= 2` clusters) lets the L3
  `boundary_evidence_gate` floor the source count at 1. They **join the always-on
  core lane** (`core_always_on=True`, `core_min_confidence=0.8`) yet carry **no**
  `surfacing_targets` (they route through the T3 `relevant_context` path, pinned +
  relevance, not `profile_block`). Rendering routes `family="boundary"` through a
  soft `_concept_boundary_header`.
- **Composite surfacing (per-kind, introduced with L18).** The turn-relevant
  concept fill in `build_relevant_context` no longer ranks by raw cosine alone: a
  `SurfaceWeights` field on each `ConceptKind` + the pure
  [`concept_surfacing.py`](../app/core/concepts/concept_surfacing.py) helper
  (`recency_boost` + `composite_score`) blend **context (cosine) + confidence +
  recency**. Defaults are context-only (so it reproduces the old cosine ranking —
  **opt-in per kind**); `boundary` opts into a recency-heavy blend so a line she
  was just reminded of outranks a stale one. Behaviour concepts weight recency
  higher than identity/value concepts, which barely care about it. The core lane
  + pinned path is unchanged (still confidence-ranked, turn-agnostic).
- `kinds_for_target(target, subject=None)` resolves the set of kind names
  routing to a target. `ConceptView.for_target` consumes it, so a new kind
  auto-flows to the matching consumer with **no consumer code change** —
  just declare its `surfacing_targets`.

## Direction of truth

Each row names the single authoring system for a claim, so the same thing
isn't derived twice.

| view / claim | source of truth | consumer / target | status |
| --- | --- | --- | --- |
| Aiko's self-model (who she is + what she values) | `subject=aiko` concepts (identity + value) | `build_relevant_context` -> T3 `relevant_context` (`yourself` headers) | **shipped (concepts-only)** |
| always-on core lane | `core_always_on` kinds (`identity`, `value`, `boundary`, `generalization`) + the openness reserve (strongest `generative`-role concepts, otherwise ineligible) | `build_relevant_context` -> `core_lane(openness_slots=)` | **shipped (L28)** — the reserve is what keeps a pinned lane of two anchors and two guides from being the whole of what she carries every turn |
| per-turn flex concepts | `surface_score` ranking + the generative floor | `build_relevant_context` -> T3 relevance | **shipped (L28)** — the floor swaps the weakest selected guide for the strongest generative concept, only on a turn whose pick is generative-free |
| concept recall tool | active concepts (any subject) | `recall_concept` | **shipped (migrated)** |
| user profile (who he is / what he values) | `subject=user` identity + value concepts | `user_profile` -> `profile_block` | **shipped (L28)** — concepts lead the block; SQLite is the floor and the `values` field is suppressed when a value concept exists |
| cluster annotation | concepts spanning a cluster | `cluster_activity` rows carry `representative_id`; readers resolve via `for_cluster` | **shipped (L28)** — the hot-path `interest_map` stays a bare `(label, size)` read; the rep id rides the mirror-joining `cluster_activity` instead |
| what a territory *means* (map-shape reflection) | concepts spanning the cluster, scoped to the `knowledge_map_reflection` diet | `KnowledgeMapReflectionWorker` -> `[mindmap]` reflection | **shipped (L28)** — capped by `knowledge_map_reflection_concepts_per_cluster` and spread across kinds before going deep into one, so two slots aren't both spent on rails |
| why a drifting interest matters | concepts spanning the cluster, scoped to the `interest_drift` diet | `InterestDriftWorker` -> `interest_drift` journal -> inner-life cue | **shipped (L28)** — one most-confident concept, resolved only for the topic actually being drafted; the diet is what stops a `boundary` winning the "why she cares" slot and turning a pull into a rail |
| which tension to raise | `tension` concepts (`tension_cue` diet) | `TensionCueWorker` -> tension cue ring | **shipped (L28)** — same single kind as before, now *declared*: a hardcoded `kind=` is invisible to the registry audit |
| whether a trajectory has gone quiet | `aspiration` concepts (`aspiration_momentum` diet) | `AspirationMomentumWorker` -> `aspiration_momentum_block` | **shipped (L28)** — declared for the same reason |
| things of hers she could offer | `subject=aiko` `pursuit` concepts (`wants_ledger` diet) | `WantsLedgerWorker` -> wants ledger | **shipped (L28)** — the last direct `ConceptStore` reader; it had its own copy of the status / subject / kind filter and its own confidence sort, neither kept in step with the view |
| what she could wonder about next | the `forward_curiosity` diet (`aspiration`, `affective`, `taste`, `pursuit`) | `ForwardCuriosityWorker` -> curiosity cue ring | **shipped (L28)** — a fourth candidate pool keyed `concept:{id}`, riding the existing `oq:` dedupe and subject quota; before it, a written-down memory row was the only thing she could be curious about |
| Aiko's quiet long-term goals | `subject=aiko` `aspiration` concepts lead; K1 `kind="goal"` rows are the floor | `_render_goals_block` | **shipped (L28)** — composed in the renderer, so `GoalStore`'s write path and cosine dedupe are untouched; an aspiration is who she is *becoming*, a goal is a to-do, and the block keeps them apart |
| transient mood / opinions | K2 beliefs | belief layer | **stays transient (decided, L28)** — a belief is a prediction about right now; what shipped is the *bias*, a `concept_hint` prior on the extractor (one-directional: nothing writes back, or the layer confirms itself) |
| her stance when he contradicts one | `kind="self"` memories **and** the `stance` diet (`subject=aiko` `value` / `taste` / `pursuit`) | `_render_opinion_injection_block` -> K29 cue | **shipped (L28)** — concept candidates skip the opinion-shape regex (their kind already establishes them as stances) and carry a `stance_origin` so the cue can't claim she *wrote* one |
| how to talk *now* (delivery style) | `communication_style` concepts (both subjects) | `build_relevant_context` -> T3 relevance only | **resolved (L28): stays on T3** — no legacy derivation worth flooring, style is inherently turn-dependent, and it is a `guide` kind, so pinning it would add a fourth standing guide surface |
| aspirations / trajectory (where they're heading) | `aspiration` concepts (`user` + `aiko`) | `build_relevant_context` -> T3 relevance + `AspirationMomentumWorker` -> `aspiration_momentum_block` | **shipped (L14)** |
| behaviour boundaries (soft guiding lines) | `boundary` concepts (`user` + `aiko`) | `build_relevant_context` -> core lane + T3 relevance (composite-scored) | **shipped (L18)** |
| abstraction / through-lines (the bigger pattern over several concepts) | `generalization` concepts (`user` + `aiko`) | `build_relevant_context` -> core lane + T3 relevance; children suppressed beneath a present parent | L20 depth-1 abstractions and the L46 depth-2 pilot |

## Thresholds are calibrated, not chosen (L45)

The confidence bars in this contract — the core lane's, the openness reserve's,
the profile block's — are **not** fixed constants at runtime. A daily worker
measures the live distribution each lane draws from and solves each bar against
a declared intent, because the same number lands in a different place on a
different person's graph. The registry of intents is
[`gate_tuning.py`](../app/core/concepts/gate_tuning.py); learned values and the
statistics behind them are in `data/tuning/concept_gates.json`.

Two consequences for a new consumer. First, **read your bar per call**, never
snapshot it at construction: `getattr(ms, "…", default)` at use time is what
makes a tuning run take effect without a restart, and a value captured in
`__init__` silently opts out. Second, a lane whose eligible pool is barely
larger than its cap has nothing to rotate through, which makes habituation
inert — so if your consumer has a cap, the bar in front of it wants a
`pool_multiple` spec rather than a hand-picked confidence.

Only read-side bars are applied. Anything that *writes* to the concept store is
measured and recorded but left alone; see **L45** in
[`backlog/personality/concepts.md`](../backlog/personality/concepts.md) for
why that line is drawn there.

## Dependency-aware retraction (L52)

The first implementation (23 Oct 2026) uses `concept_dependencies.py` and the
existing L3 lifecycle, without a second belief store or an LLM call. The direction
of `depends_on` is **source -> conclusion**, consistent with `evidence`. Its
meaning is membership in a recorded sufficient support set: every member of one
set must remain valid; any valid set can keep the conclusion viable. Cold KV
receipts store only source IDs and semantic fingerprints; graph edges index
membership. Subsumed sets are removed, but different source revisions remain
distinct observations of support. These sets do not add independent confidence
votes; L49 still owns the independence question.

L2 captures support on creation and complete reinforcement. For ordinary `set`
evidence, each admitted observation is an alternative; for `sequence` and `meta`
evidence and user boundaries, the complete proposal is required together.
A request can depend on a second message for its scope. A separate complete
reinforcement can supply an alternative. A partially admitted
proposal never becomes a smaller sufficient conjunction. On a legacy claim's
first reinforcement, available existing evidence is captured first, preserving
generalization's existing any-two-base policy when representable within the cap.
Historical `self_correction` concepts are excluded. These are structural policies,
not an entailment model: a future semantic proposer can register explicit minimal
sets through `ConceptStore.dependencies.add()` without changing the graph contract.
For manifested proposer inputs, source fingerprints are frozen before generation;
an edit/deletion during generation rejects the stale proposal, and admission checks
the fingerprints again before writing receipts. Inputs without a reconstructible
manifest retain the admission-time check only.

Source validity is read from SQLite and the concept mirror: missing rows or
dependency edges, changed claim/memory wording, superseded memories, L15's explicit
inaccurate/superseded revision stamps, memory
confidence below 0.4, missing recorded source messages, inactive concepts and
unresolved recorded disproof all prevent a support set from certifying a claim.
When a premise has a versioned reflective transcript receipt, changed or deleted
messages in that receipt invalidate its support on the next lookup, even when
the materialized memory is unchanged. The receipt checks input integrity.
The conclusion's semantic support requires a separate judgment.
Confidence, reinforcement timestamps and salience alone are not semantic revision
fingerprints. Changed content requires a fresh admission before it can support
the old conclusion again. Unknown historical lineage stays unknown.

When the evidence assessment finds surviving support sets, the packet starts
its excerpts from their direct sources. A withdrawn diary premise stays in the
evidence graph for inspection. Exact-ID recall of a claim that lost all support
still exposes its history with the failed support verdict.
[Isolated repair replay](../tests/test_concept_support_repair_replay.py)

L3 stores the latest content-free assessment, including which alternatives remain
and which premises failed, and marks immediate dependents due when the assessment
changes. Processing remains incremental through the existing due/stalest lanes;
no recursive state mutation occurs. Unsupported active claims return to candidate
status and cannot promote while support remains invalid. Support loss applies no
contradiction penalty and never asserts the opposite. Confidence accrual and
promotion source counts use surviving support, with meta confidence bounded by
the strongest valid set's weakest premise. Ordinary age/confidence gates remain.

Every assessment is capped at 256 visited claims/members and eight concept levels;
admission permits at most 32 alternatives and 24 members per set. Cycles, missing
data and exhausted budgets fail closed. Admission rejects oversized sets instead
of truncating them into a different claim. Alias merges preflight the receipt
graph before any edge mutation, refuse cycles or increased dependency depth, then
remap references and fingerprints onto the canonical concept. A stale source
revision must remain stale through a merge.

**Deletion and prompt policy.** Memory/concept/edge deletion leaves failed source
references in dependent receipts, so lost evidence cannot become a smaller valid
set. L25's delete hook/orphan sweep still reconciles evidence edges and counts.
Deleting the conclusion removes its own dependency receipts and latest assessment;
dependent receipts keep only IDs/hashes, never deleted source text. Existing
learning-event/alias historical snapshots retain their established retention
policy. Deleting a known originating message also prevents its materialized
memory from certifying tracked conclusions. This is not a general source-erasure
cascade: legacy memories without recorded message lineage cannot be inferred.

Active and candidate store selection checks live dependency validity **before**
top-k clipping, including already-cached embedding matrices. Cluster lookup and
spreading activation apply the same gate. An invalid derived candidate cannot
return through L30's ordinary open-question selection. Existing assembled or
in-flight prompts and old chat transcripts are not rewritten; the next ordinary
assembly reads current support. Provenance (`concept_provenance`, REST and the
existing MCP drill-down) includes the live dependency assessment and support sets.

### Live depth-2 generalizations (L46)

New generalizations use premises at one level. A depth-1 proposal cites at
least two active base concepts. A depth-2 proposal cites at least two active
depth-1 generalizations about the same subject. Explicit and cosine-based
reinforcement keep these levels separate. The stacking pass gives near-twin
labels one slot and asks for a concise shared principle with its scope intact.

For an existing structural depth-2 row, recall and the lifecycle worker require
at least one viable recorded set of depth-1 generalizations. A surviving set of
base concepts cannot keep a depth-2 claim eligible when its abstractions fade or
change. The same guard excludes rows past depth two from ordinary selection.
Raw rows and historical events remain inspectable. The Abstraction stack report
shows current eligibility alongside stored depth and recent T3 records grouped
by the row's current depth. Shared original observations and the usefulness of
the inferred principle still need a semantic review.

#### Patterns in Aiko's own choices (L94)

For a new preference, the existing batch review can compare explicit
reasons for liking different things without seeing the draft label.
It can name the shared appeal or decline the comparison. For direct
positive tastes, even when reasons cannot be safely separated from
their context, the reviewer can derive the shared quality from the
full observations without seeing the proposed label. Features that
always occur together can stay together until her own reactions help
distinguish them. When each of those statements gives an explicit
reason, the reviewer can compare those reasons side by side while
keeping the full context. Every part of a proposed combination needs
support. Other claims are checked against the full statements.
A feature that stands out against its surroundings needs
that surrounding context in the comparison. Reinforcement always tests
the existing label. For a value, the same review considers who chooses,
what the choice costs, and whether each source supports restrictions on
people or circumstances. Incomplete support or a reported unsupported
restriction prevents admission. When all the observations state a tradeoff
explicitly, the reviewer can derive a new value directly from those statements.
It doesn't see the draft's characterizations of the people in them.
The stored rationale keeps the original concept labels. No additional
model call is scheduled.

When a self-generalization reaches the conversation, the rendered note
identifies Aiko as the speaker. Its confidence and supporting material stay
attached. The other person's view and any explanation for the pattern need
their own evidence. This framing is confined to Aiko's generalizations.

A usual preference can matter alongside a present wish, a tradeoff or a
different priority. A one-time choice need not overturn the usual pattern.
A newer explicit change of taste can supersede it in conversation. The
renderer doesn't edit the stored concept or require a particular choice.

When learning a taste, a singleton report explicitly limited to one
occasion can be set aside before proposing or reinforcing a taste. Mixed
accounts, clusters with additional material and recurring conditions
remain available for judgment. The same check keeps an explicitly
one-off taste label out of the first self-generalization review, including
mixed batches. Its record stays intact. A change to a supporting taste
still goes through the normal dependency check.

For a named recurring pursuit, each new independent activity receipt
binds the unprompted planner choice, original completion time and run to
the executor result. The [reader](../app/core/concepts/choice_observations.py)
checks the simulated operation and target against the saved episode.
Three distinct runs, completion events and episodes for the same activity
must survive among complete singleton alternatives, matching the pursuit
admission threshold. The reviewer gets only the operations and opaque
source references. A repeated note, prompted action, journal prose,
unverified older choice or missing effect adds no vote. Neither fictional
content nor the reason for an action becomes an observed fact.

The depth-one [Aiko proposer](../app/core/concepts/proposers/generalization_aiko.py)
shares its normal synthesis batch with three [specialized comparisons](../app/core/concepts/proposers/self_patterns.py).
The concept provenance response derives `meta_subtype` from the parent's
positive concept edges. It reports the shape of the evidence, including for
older rows. It does not certify that an older row passed the new review.

| Same-subject children | Subtype | Question |
| --- | --- | --- |
| `taste` | `preference_pattern` | What quality attracts her across different subjects? |
| `value` | `value_pattern` | What principle matters to her under different tradeoffs? |
| `pursuit` | `pursuit_pattern` | Which way of working does she choose across activities? |

These are specializations of `generalization`. They retain its evidence
edges, depth, lifecycle, promotion gates and existing conversational routes.
Mixed first-level children use the same comparison without a new subtype.
Higher levels keep ordinary generalization. A shared subject alone cannot
establish one of these patterns.

When multiple accounts explicitly describe a contrast, the taste reviewer
can see a pair of words recurring across all of them. The words are a
question for the reviewer. It still has to find the same appeal in every
source, explain a rival reading and distinguish the two. For this narrow
comparison a new label must keep both words. Overlap by itself earns no
support, and the original observations remain the evidence.

For a specialized or mixed proposal or reinforcement the review requires a pair
of children with disjoint recorded source roots. The bounded check follows
viable support sets, skips reflection as a vote and treats missing lineage
or an oversized set as unknown. Disjoint sources can still describe one
occasion. A candidate that pastes two separate long excerpts from its
children is skipped. For tastes and values the separate comparison sees
the proposed claim and child labels without the proposing rationale. It
must support the whole claim for every listed child.

The reviewer supplies a competing interpretation and a hypothetical
choice separating the two readings. Missing, identical or empty comparisons
cannot certify the proposal. Each cited child needs known roots. The writer
keeps the original child statements as rationale and leaves these hypothetical
tests out of evidence. A label must stay in the first person. Introducing the
conversation partner by name or an explicit motivation requires matching
support in each child. These checks cover recognizable wording only.

For pursuits the reviewer sees the observations for that group without
the proposed label. The comparison can set aside a trailing explanation
given for only one action, including a purpose denied in another example.
The reviewer reconstructs one technique (up to 16 words and 160 characters) independently and must quote an
action from every cited child. The reviewed method becomes the label.
The child statements supply the rationale, preserving any distinct reasons
at their original scope. Two objects joined by “and” can share one
operation when expanding the phrase recovers both observations exactly.
Explicit signs of compulsion, compound methods
and common purpose clauses without matching wording in each observation
can block the proposal. These checks are conservative and incomplete.
Reinforcement by ID or similarity requires the same reviewed wording
(ignoring case and final periods), so a shorter method cannot strengthen
an older claim with an added motive. The draft identifies routing metadata
only. This does not rewrite existing concepts.

Up to four eligible claims share one additional model call
per eligible synthesis batch, including focused retries. This runs on
the existing worker schedule. No new chat call or periodic worker is needed.
The result is a candidate subject to the normal dependency checks.

Run `python -m scripts.pattern_transfer_replay --seed 71` and repeat
with 193 to compare fresh candidates against their children. Questions
are withheld during synthesis. Both arms have a 224-character evidence
allowance and 128 output tokens. A prompt gap above 48 tokens, missing
comparison, false pattern, regression, second-person wording in a parent
explanation or no net gain holds the pilot. Review explanations manually
even after a clean score. This offline check cannot promote a candidate,
change the depth cap or enable surfacing.

#### Generalization review history

The synthesis worker reviews one subject and target depth at a time. Each
successful review records the UTC completion time, policy version, IDs and
input revisions of all premises offered together, and batch outcome. The
concept provenance endpoint exposes the latest ordinary review and latest
focused reconsideration at each level under `generalization_reviews`. The
outcome belongs to the batch. Being offered together does not imply that the
model cited either premise. A usable empty answer records zero proposals.
Older installations begin with unknown review history.

Receipts share the existing per-subject generalization signature keys in
`kv_meta`. A batch stays available while it is the latest for any member.
Only IDs, hashes, times and accounting data are persisted here. A later
review of one member preserves its former partners' last complete batch.
Focused reconsiderations reload current premises and leave ordinary review
coverage intact. In the Evolution panel, expanding a concept shows the most
recent review time and partner IDs for each level and review type.

Each level persists its proposals and routing decisions before recording
completion. An unfinished batch records handled proposals for restart. Failed
model calls, cancellation and changed inputs leave the batch eligible. New
and revised premises get priority in a bounded, diverse pool, with familiar
premises available for comparison. Claim wording, scope, surviving support
alternatives, a coarse confidence band and activity affect the review revision.
Stacked inputs also carry a bounded sample of supporting patterns and source
references. Matching source references signal recorded overlap. Gaps remain
unknown. Review time is independent of lifecycle evaluation and reinforcement.

The target depth selects the required premise level for ordinary synthesis,
focused retries and validation. Base concepts support target depth one.
Higher levels require same-subject generalizations exactly one level below
the target. The maximum supported depth remains two.

**Rollout limits.** New L2 admissions and reinforced legacy rows participate;
untouched historical claims and other creation paths remain `legacy_untracked`
and keep existing lifecycle behavior. Frozen message/URL manifests are not a full
semantic dependency graph. Destructive memory merges that change source content
need fresh admission rather than automatically inheriting semantic support. The
L51 situation workspace still replaces its bounded record on correction; this
slice does not introduce persistent dependencies between its local hypotheses
and the durable concept graph. No live database migration/backfill is performed.
Cluster dependencies currently track their representative memory, not every
historic member or an independently edited cluster digest. Changes outside those
recorded dependencies require later admission/review; lineage is not reconstructed.

## Recipe for a new consumer

1. Take a `ConceptView` (a late-bound provider is fine — see
   `concept_view_from(self)`).
2. Declare a `ConceptDiet` for it in
   [`concept_diets.py`](../app/core/concepts/concept_diets.py) — kinds,
   subject scope, `weight`, and a `rationale` a reader can argue with — and
   read via `for_consumer(name)`. Skip this only for a *producer* of
   concepts (the exclusion principle above) or a consumer whose question is
   genuinely "the concepts nearest this turn" / "spanning this cluster",
   which are `relevant` / `for_cluster`. Never a hardcoded `kind=`: the
   registry can only audit reads it can enumerate.
3. Resolve grounding via `evidence_labels`.
4. If the consumer feeds a named prompt block, declare the kind's
   `surfacing_targets` and read via `for_target(...)`.
5. Fall back to the legacy derivation when the concept result is
   sparse/immature (concepts upstream, raw derivation as the floor).
6. Add a row to the direction-of-truth table above.

The live `ConceptView` consumers are `build_relevant_context` (the T3 core
lane + relevance surfacing, including Aiko's `subject=aiko` self-model) and
the `recall_concept` tool — read those for the end-to-end pattern; for a
diet-shaped worker read `ForwardCuriosityWorker` or
`_render_opinion_injection_block`.

See also [`backlog/personality/concepts.md`](../backlog/personality/concepts.md)
(L24 contract, L28 rollout — shipped), [`docs/configuration.md`](configuration.md)
for the diet / openness knobs, and
[`rules/code-conventions.md`](../rules/code-conventions.md).
