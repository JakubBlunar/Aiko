# Grounded reasoning with selective context (RS-series)

**16 December 2026.** [Replay follow-ups 41–49](../reviews/independent-thinking-2026-12-16.md)
cover selection in shadow, linked requests, near-matching identifiers,
dependency invalidation, two cue budgets, independent hypotheses and
combined answers. RS5 still needs complete accounting across real bundles.
RS9 needs evidence of usefulness beyond inclusion or engagement. The
October source review below describes the earlier state.

**24 Oct 2026 analysis; 28 Oct update: RS2 has a bounded implemented first slice.**
Other RS items remain open. See the [concept/pattern rollout](../rollouts/concept-pattern-rollout.md).
This review inspected checkout `b8a651e`, including retrieval, concept rendering,
prompt assembly, cue admission, tool dispatch, the situation working set and the
post-reply second thought. It did not inspect personal conversation content, run
inference, restart the app or measure the currently loaded model. Historical
measurements linked below retain their original dates; they are not a new baseline.

The objective is for Aiko to give grounded replies and explain their basis when
useful, while preserving conversational speed and prompt-cache reuse. More
retrieved material, more private thinking and more explicit reasoning prose are
candidate interventions, not success measures.

## Recommendation

First measure the complete source-to-answer path and preserve usable evidence
references. Then select a smaller, sufficient working set and remove competing
optional steers. Trial an automatic reasoning tool only on turns with a specific
material uncertainty. Keep changing evidence in existing dynamic context/tool
results and preserve the stable prompt contract.

This is a set of bounded follow-ups to existing owners, rather than a replacement
memory architecture. L49-L52, K92/K97/K100/K101, P43/P50/P52 and L55/T5 already own
much of the necessary machinery. Their implemented pilots should remain intact;
the RS items specify remaining integration and evaluation work.

## What the system currently does

1. SQLite holds messages and durable memory metadata; LanceDB supplies retrieval.
   [RagRetriever](../../app/core/rag/rag_retriever.py) gathers memories, messages
   and documents, adds recency/provenance/other ranking signals, and can expand
   through topic clusters. Dates and inferred/uncertain memory markers already
   exist. The missing feature is not simply another relevance search.
2. [ConceptView](../../app/core/concepts/concept_view.py) is the common concept
   read facade. Active concepts contribute a pinned core lane, topical flex lane
   and activated neighbours; provisional hypotheses have a separate register.
   L49 exposes bounded source-independence reports, L50 scopes a communication-
   style pilot, and L52 validates recorded structural support sets. Historical
   lineage and semantic sufficiency remain incomplete, explicitly documented in
   [the integration contract](../../docs/concept-integration.md).
3. [build_relevant_context](../../app/core/session/inner_life_part1.py) collects
   those candidates and passes them to the pure
   [ContextBudgetSelector](../../app/core/session/context_budget_selector.py).
   Selection admits pinned concepts, source floors, then a weighted greedy fill
   of memories, clusters, concepts and hypotheses. These share the T3 reservation.
4. [PromptAssembler](../../app/core/session/prompt_assembler.py) registers **127
   block names in this checkout**, including 82 T6 detectors. These are registered
   slots, not 127 nonempty blocks per turn. Providers build most of the system
   base first; conditional handling and stance run before T3 is selected and
   inserted into its earlier reading position. T3 is reserved before history,
   but after the rest of the system base has consumed capacity.
5. [Cue policies](../../app/core/proactive/cue_accounting.py),
   [pool claims](../../app/core/session/cue_pool_mixin.py) and
   [stance](../../app/core/conversation/stance.py) supply topical/freshness/cadence
   gates, staged pooled consumption and bounded optional-offer competition.
   `POOLED_CHOICE_BLOCKS` currently contains six blocks. Most other optional
   offers are still separate providers; a stance choice is not general semantic
   comparison or removal of every competing instruction.
6. The [situation working set](../../app/core/conversation/conversation_situation.py)
   and its [provider](../../app/core/session/conversation_situation_mixin.py) can
   retain a bounded goal, user-cited facts/constraints, tentative alternatives,
   unresolved premise and proposed check/result. K101 can open a strict recall-
   only tool pass for one fresh need. That is a useful existing entry point;
   it is not a general same-turn evidence or reasoning planner.
7. [TurnRunner](../../app/core/session/turn_runner.py) may perform a tool decision
   before streaming the substantive reply. Enabled schemas are narrowed by
   [tool_pass_gate.py](../../app/core/session/tool_pass_gate.py); the no-tool
   escape and provider-specific round limits remain significant. Speech is
   released in chunks during streaming, so a later check cannot retract words
   already heard. K96's
   [second thought](../../app/core/proactive/second_thought_worker.py) instead
   reviews a completed reply and publishes a future cue. It cannot ground the
   opening sentence of that completed reply.
8. The T0-T6 ladder, stable ordering/banding, explicit breakpoint construction,
   [prefix diagnostics](../../app/core/session/prompt_prefix_telemetry.py) and
   provider usage already address caching. K96 deliberately reuses the system
   bytes, breakpoint offsets and session affinity. Actual reuse still needs
   provider usage evidence; an identical prefix alone is not a measured cache hit.

See [prompt-surfacing.md](../../docs/prompt-surfacing.md) for the broader ownership map and
[context-budget.md](../../docs/context-budget.md) for T3 sizing. Source takes precedence
over older inventories or implementation-status paragraphs in those documents.

## The unresolved design problem

### Four different meanings of "why"

- **Why selected:** a concept won through similarity, confidence, habituation,
  importance or standing. L35/L41 expose/frame this. Selection is not evidence.
- **Why believed:** which observations support the claim, whether they are
  independent, and what revisions or counterevidence exist. L49/L52 address
  parts of this, but those records are not generally carried into the reply.
- **Why applicable now:** whose claim it is, its context, time and exceptions.
  L50 covers one pilot; an old preference or inferred situation is not current
  authority merely because it is semantically close.
- **Why the conclusion follows:** which mechanism or inference connects those
  premises, what alternative survives, and what observation would discriminate.
  L51 supplies working state; L53/L54 remain the main open experimental owners.

A more convincing lead-in cannot substitute for the other three kinds of why.
The desired output is a concise grounded conclusion or an honest uncertainty,
not a transcript of private chain-of-thought.

### Relevance is not the marginal value of another item

The selector orders individual candidates by `relevance * source_weight` after
pins and floors. It has no joint representation of which evidence is already
sufficient, which candidates repeat one root observation, which missing premise
could change the answer, or which two claims apply in different contexts.
Moreover, its inputs are not calibrated probabilities: memory scores include
priors/bonuses/penalties, concept scores blend other signals, and cluster scores
are centroid similarities. Comparable numeric ranges do not prove comparable
usefulness. Greedy selection can leave space unused; that is currently a
consequence of gates/caps/cost, not an explicit sufficiency decision.

This is a plausible source of unnecessary inference work, **not a measured
explanation of confusing replies**. A controlled context ablation must separate
missing evidence, distracting evidence and a model failing to use correct evidence.

### The graph contains more provenance than the hot prompt exposes

Concept rendering uses hedged labels and up to two shortened evidence labels;
the optional rationale clause applies to pinned concepts. That makes sense for
size, but offers limited support for a precise explanation. `recall_concept`
already expands support and related concepts, yet its returned concept object
omits the concept ID and its evidence snippets contain only truncated text.
They do not carry source IDs, dates, provenance or applicability. Related links
are not a substitute for evidence references on each supporting observation.

The first opportunity is a better read projection over existing stores, with
selective expansion. Dumping the whole graph into T3 would amplify both cost and
the interpretation burden.

### Capacity, attention, latency and cache cost are separate budgets

T3 can fit inside the window while still being distracting. A large stable
persona can be cheap to reuse while still occupying model attention. A smaller
dynamic packet can cost less overall despite a lower cache-hit percentage.
Extra reasoning consumes inference/output budget and wall time even when its
input is cached. Provider schemas, routing, eviction and request shape can also
affect reuse; local block hashes only describe part of that system.

P52 already fixed one source of excessive concept turnover. Its remaining size
and topic-aware continuity work should be evaluated, not reopened as if no
stabilization exists. P51 measured global summary/RAG deduplication and closed
that proposal; repeat it only with new evidence. Narrow same-source redundancy
within a selected evidence packet is a different question.

### Selection receipts can overstate what was actually available

The T3 builder estimates candidate costs, renders sections, then clips the
combined string. It subsequently marks the selected memory hits surfaced,
updates selected concept habituation and snapshots the original selection.
Those operations do not intersect selection with item boundaries in the clipped
text. Estimates also omit some headers/grounding; expanded digests can be longer
than the memory candidate estimate. This is a source-level accounting risk,
not a measured clipping rate. Pool staging protects its covered claims, but
does not make T3, previews and every provider side effect transactional.

If an evaluator treats selected, included, used and heard as synonyms, it can
misdiagnose the model or train a selector against the wrong outcome.

## Backlog proposals

### RS1. Establish an end-to-end reasoning, attention and cost baseline

**9 Dec typed baseline, partial.** Run `python -m scripts.reasoning_evidence_replay`
at seed 71 and repeat with `--seed 97`. The [replay](../../scripts/reasoning_evidence_replay.py)
creates a separate synthetic SQLite store and LanceDB index per episode.
Each question asks for an exact identifier or UNKNOWN. A similar wrong
object remains available in every arm. Compare ordinary retrieval, an
absent fact, withholding its message and memory hits, and masking its
identifier after selection. The report separates source message identity,
candidate delivery, rendered context, assembled prompt, actual chat
requests and exact reply. Inspect path and reply scores separately.

On local Qwen 9B with Qwen3 Embedding 0.6B all 16 paths reached the intended
condition. The four ordinary turns returned the right identifiers. The
exhibition label yielded six correct abstentions. All six missing drawer
answers asked which item the user meant despite the explicit fallback.
Each typed turn used one query embedding and one chat call after setup,
with 1,239–1,276 reported input tokens and 2–61 output tokens. Observed
turns took 84–496 ms. This was an uncontrolled warm local run. Cache and
reasoning counts were unavailable. No latency threshold follows from it.
The scorer tests also inject an incorrect answer with the right evidence
present. These fixtures start at sourced memory admission. Extraction,
ordinary conversational answers, worker and audio timing remain open.

**9 Dec clarification follow-up.** With explicit fallback guidance, the
same two cases passed all 16 source paths and exact replies across both
seeds. The earlier six unnecessary drawer questions disappeared. The
additional workshop ticket question reverses the order of the fallback
and answer instructions. It matched the exact response in four of eight
trials. In the other four it explained its uncertainty before saying
UNKNOWN. No incorrect identifier or clarification appeared in those replies.
Total exact replies were 20/24. This is a prompt-sensitive result on one
local model. It does not establish exact formatting in ordinary chat.

Running the separate clarification fixtures through a synthetic route at
seed 71 passed 7/10, including all three unresolved references. A resolved
office fan drew another question, the spreadsheet goal got several
questions, and the basil substitute reply ran to the token limit. Those
requests do not contain a fallback and remain separate follow-ups.

**9 Dec office fan follow-up.** The previous prompt placed the assistant's
question last in the system instructions and showed two consecutive user
messages. The model repeated the question after the user chose the office
fan. Preserving speaker order and guiding the current reply produced
“office”. A separate failure on a changed notebook choice used Aiko's
self-edit markup and left a sentence fragment. For explicit short
replacements the reply prompt now presents the final identification.
See [prompt surfacing](../../docs/prompt-surfacing.md) for scope.

Run `python -m scripts.clarification_replay --isolated --seed 71` with
`--case followup_answered --case short_choice --case other_choice --case correction`,
`--case reverse_correction --case unclear_revision --case new_pair` and
`--case still_ambiguous --case different_request --case time_answered`.
Repeat at seed 97. All 20 targeted runs passed on local Qwen 9B, including
streamed and saved text. A shared color still prompted a question and the
new request superseded the old one. The time control checked the supplied
time and recipient, not strict brevity. These fictional cases do not
establish ordinary usage. The spreadsheet and basil cases remain separate.

**9 Dec help request follow-up.** In a fresh baseline the spreadsheet
opener got one question, but Aiko asked for confirmation when the previous
turn already specified a sum. A wording-only trial also offered several
possible tasks. The reply reader now decides between a goal question and
answering the task. Run the isolated clarification replay with
`--case goal_missing --case collection_goal --case unrelated_goal --case named_action`
and `--case goal_supplied --case goal_in_history --case goal_answered`.
All 14 goal checks passed on local Qwen 9B at seeds 71 and 97. She asked
once for an unspecified goal, ignored a completed unrelated goal, sorted
the names and used the stated cell range. After a clarification the
requested formula was correct but surrounded by extra prose. The
answer-only follow-up below covers this case.

**9 Dec single suggestion follow-up.** The basil reply previously expanded
into several substitutes and hit the token limit. A shorter prompt alone
still asked for details about a desk bookend. In a constrained bookmark
trial Aiko suggested using a wet ribbon after choosing a paperclip.
The existing reply reader now considers available options and exclusions
before choosing one suggestion. No public list or second planning call
is needed.

Run the isolated clarification replay with `--case answerable_with_choices`,
`--case creative_request --case single_title --case desk_pick` and
`--case use_limit --case different_limit --case two_picks`. Review the
answers as well as the length and list checks. A short answer can still
be impractical. The desk suggestion, for example, depends on a pot heavy
enough to hold the books. Local Qwen 9B passed all 14 checks across seeds
71 and 97. It picked oregano, chose ribbon when metal was excluded and
paperclip when the ribbon was wet. The explicit two-name request still
got both alternatives. These are isolated replay results.

**9 Dec answer-only follow-up.** The baseline added prose around the
formula and a greeting to a sum. In an early trial the short-answer
reader guessed a choice without any options in history. A bare unresolved
reference now keeps ordinary clarification available.

Run `python -m scripts.clarification_replay --isolated --seed 71` with
`--case goal_answered --case formula_normal --case answer_only --case just_give`,
`--case normal_answer --case first_instruction --case normal_city --case time_only`,
`--case still_unknown --case ambiguous_brief --case known_brief --case quoted_style`
and `--case explain_again --case followup_answered --case different_request`.
Repeat at seed 97. Local Qwen 9B passed all 30 targeted checks including
streamed and saved text. Both runs gave exactly `=SUM(B2:B8)` on request,
explained the formula otherwise and asked which item when the choice
was missing. A later explanation request got a conversational reply.

**9 Dec shared conversation follow-up.** The baseline `normal_city`
mentioned prior chats without a source. The invited version described
nonexistent chats as general. Early trials also treated a detail from
the current question as a memory and invented a connection between a
clay fox and a real but unrelated appointment. Ordinary replies now have
optional guidance. Direct invitations use the existing reply reader to
look for a concrete connection and check the proposed quotation against
earlier turns or personal recall. See [prompt surfacing](../../docs/prompt-surfacing.md).

Run `python -m scripts.clarification_replay --isolated --seed 71` with
`--case normal_city --case city_history --case city_invited --case city_empty`,
`--case city_unrelated --case fan_link --case fan_empty --case episode_resolved`,
`--case episode_ambiguous --case answer_only --case goal_answered --case normal_answer`,
`--case craft_link --case craft_empty --case craft_unrelated` and
`--case bird_empty --case bird_history`. Repeat at seed 97. Local Qwen 9B
passed 34/34 checks including streamed and saved text. Review the words
too. Aiko volunteered the tram postcard and the aunt's parrot only with
matching history. She connected the clay fox to the sister's pottery
and left the unrelated appointment out. The fan pair used a selected
five-day-old episode versus no supplied episode. This tests using the
evidence after selection, not deciding to retrieve it in ordinary use.
The empty bird reply still guessed the user might enjoy watching a bird
mimic speech. A preference guess is separate from recalling a past chat.

**9 Dec speaker follow-up.** In a recalled chat snippet “You said”
means Aiko spoke. In the baseline she took ownership of the user's jar
of sea glass and treated her own suggestion as something the user told
her. The invited connection reader now separates “what I told you”
from “what we discussed” in both visible history and recalled snippets.
The latter can include her own suggestion. Review who proposed the idea
and whether the reply implies it happened. Similarity between two objects
also leaves open whether either inspired the other.

Repeat the preceding replay with `--case glass_report --case glass_assistant`,
`--case glass_suggestion --case glass_discussion --case glass_recent` added.
The snippet fixtures supply the rendered speaker labels directly, so they
exercise interpreting retrieved text, not search ranking.
Local Qwen 9B passed all 44 targeted checks at seeds 71 and 97. She
identified the user's windowsill jar, withheld her own proposal when
asked what the user said and recalled it as a suggestion when asked
what they discussed. In the recent exchange she also implied the user
had the box they saw. The item ownership follow-up covers this gap.

**9 Dec item ownership follow-up.** The baseline treated a sighting as
“what you have.” Early trials could also identify a lender as the owner
or mistake trying something on for borrowing it. The existing reply
reader now checks the speaker's words on direct ownership questions.
Ordinary reactions and invited links can stay with what was seen or
suggested without deciding who owns it.

Repeat the preceding 22 cases with `--case glass_owned --case lamp_seen`,
`--case lamp_borrowed --case lamp_owned --case lamp_news` and
`--case coat_seen --case coat_owned --case coat_other`. Local Qwen 9B
passed 60/60 targeted checks across seeds 71 and 97. She recalled the jar
idea in both versions and mentioned buying the sea glass only after an
explicit purchase. The lamp and coat pairs covered the next turn and
the same turn, including a named third-party owner. These fictional
replays check replies and their stored text. They don't test long-term
extraction or resolve conflicting ownership records.

**9 Dec item extraction follow-up.** The original six fictional
extractions retained the event verbs but had no structured participant
spans. One paraphrase assigned an unsupported gender to the buyer.
The [memory guide](../../docs/memory-time-quality.md) describes the
bounded source check. Run
`python -m scripts.participant_memory_replay --items-only --seed 71`
and repeat at seed 97. Inspect proposals and
reopened SQLite rows separately. The two-day cases cover seeing then
buying the same box and borrowing then buying the same lamp. Controls
cover trying on a coat, an ordinary purchase, a sighting at a market,
a rental and a purchase for another person.

Local Qwen 9B with Qwen3 embedding 0.6B retained all nine events on
each seed. All 18 saved notes matched their source, action and expected
participants after reopening SQLite and again after promotion. The
fixtures ask for a journal entry, then simulate uses and elapsed time.
They test preservation, not how often casual mentions earn promotion.
The separate merge replay still retained the nickname-as-actor pair
in both arms. The item changes did not address that earlier limitation.

**9 Dec delayed purchase follow-up.** In the original lamp replay the
worker combined two events in a single batch. Across batches it saved a
named purchase supported only by “I bought it.” With a competing rug it
guessed the rug. The [memory guide](../../docs/memory-time-quality.md)
describes the bounded reference check and its limits.

Run `python -m scripts.participant_memory_replay --references-only --seed 71`
and repeat at seed 97. Local Qwen 9B and Qwen3 embedding 0.6B passed
8/8 fictional cases after reopening SQLite and after simulated promotion.
Both lamp schedules and “I ended up buying it” for a folding bike kept
the loan and purchase distinct, with both messages behind the purchase.
The competing case retained both loans and assigned no purchase.
These journal requests exercise extraction and retention. Spontaneous
recall in conversation and longer topic changes remain untested.

**Priority: first. Effort: medium. Owners: L55/T5, P43/G6 and P24.**

Extend the existing [reasoning evaluator](../../scripts/evaluate_concept_reasoning.py)
and [T5 track](testing.md#t5-llm-behavioural-eval-suite-separate-track-not-a-ci-gate)
with isolated source-to-reply episodes. The current bounded supplied-note and
accounting evaluations do not establish retrieval/extraction/reply quality.

Use synthetic contrasts: useful missing evidence; irrelevant true memories;
duplicate derivations of one episode; stale versus current claims; a scoped
preference; a retracted premise; a short follow-up with an ambiguous referent;
ordinary banter; a correction after a proposed explanation. Compare current
assembly, smaller selected context, provenance-preserving context and selective
reasoning, with ablations and held-out paraphrases. Hold routes, versions,
history and output budgets fixed; repeat trials and report warm/cold conditions.

Measure unsupported assertions, correct source attribution, correction retention,
appropriate abstention, decision-changing evidence use and unnecessary questions.
Also measure all calls, input/cached/uncached/output/reasoning tokens when known,
worker queue wait, end-of-speech-to-useful-audio p50/p95, interruptions and failed
or late computations. Unknown provider metrics stay unknown. Review naturalness
and spoken qualifications separately; an LLM judge is not sole ground truth.

**Acceptance:** reproduce a fixed baseline and distinguish retriever omission,
assembly omission and failure to use included evidence. Agree quality, cost and
voice/typed latency limits before tuning. Add no routine live model calls and
use isolated stores through the managed test runner for deterministic checks.
No personal transcripts or live relationship mutations belong in the fixture set.

### RS2. Preserve evidence identity through concept recall and compact context

**17 Dec, immediate revision.** In
[`concept_replacement_replay --immediate`](../../scripts/concept_replacement_replay.py)
the original DeepSeek 9B run at 127 retained one of three links.
Two correct replies hid missing pairs by using raw recall. One
full request citation can now locate the adjacent correction within
the collector's visible turns. Both messages still go through admission.
With a fresh packing-list change, all four revisions at both 71 and
127 stored both sources, formed one active revised concept and returned
both actions in order via concept recall three simulated days later.
The same histories repeated. Implicit changes and ordinary use remain open.

**17 Dec, additions.** Both original choir notes survived but the tool
returned only the piano. A verified neighboring preference can now carry
the lyrics too, without a replacement link. With a recurring packing
practice control the same replay returned two separate requests in
order in both activities at both seeds. A one-off packing instruction
at 127 yielded no notes and a correct reply through chat search.
This keeps temporary tasks optional for the collector. No live evaluation.

**28 Oct: partial implementation.** Bounded recall now carries source IDs/revisions, authority,
timestamps, applicability, support coverage and validity; grounded hunches receive a compact
basis and unresolved point. The excerpt/full-depth caps are 1 and 16 respectively. These
contracts have deterministic regression coverage; semantic sufficiency, historical coverage
and real-model quality remain unvalidated. The broader proposal below is retained.

**18 Nov:** Concept recall checks current applicability before selecting a query
result and omits related claims with obsolete or unavailable scope. Exact-ID
inspection retains the evidence and reports supersession, date validity or a
changed qualifier source. The regression advances an isolated clock and edits a
scratch source to exercise the same selection on a warm concept matrix.

**4 Dec 2026.** A topic lookup can now recover the two user messages behind one
explicitly replaced request. The [local replay](../../scripts/concept_replacement_replay.py)
seeded fictional choir and book-club corrections in separate stores. In 12
normal turns (two activities, three questions or evidence conditions, two
seeds), the local model gave the current request four times, recalled the
original four times, and asked for the original all four times its message was
missing. The seeds produced identical replies. In both current book-club
turns Aiko also volunteered to write the card. The replay exercised retrieval
and reply generation with the links already stored and only concept recall
available. Ordinary tool selection, formation of those links in conversation
and broader support for other kinds of concept evidence remain open.

**4 Dec follow-up.** The same replay now accepts `--formation` to start with a
fictional conversation and empty stores. Originally the model could answer by
searching chat even when extraction and synthesis had lost the correction.
The formation check inspects the active concepts and the stored link, then
opens a fresh chat three simulated days after the first request and inspects
the chosen tool and the two messages it returned. At seeds 71 and 72, the
local 9B model linked all six corrections across choir rehearsal, book club
and drawing practice. Both different-activity controls kept the requests
independent. In all eight later turns Aiko chose concept recall and identified
the original action. The fixture runs extraction, the user communication-style
pass and lifecycle between exchanges, with five local tools available for the
later turn. Corrections arriving before the original is learned, implicit
changes, and ordinary use with the installed configuration remain open.

**Immediate corrections, 4 Dec.** The [replay](../../scripts/concept_replacement_replay.py)
also accepts `--immediate`. Both exchanges reach the same extraction batch
before the communication-style or lifecycle worker runs. An empty-store
baseline merged the old piano detail into a request to hum, and treated
describing and tracing an outline as interchangeable. The revised path keeps
one current request with both original messages. The isolated local 9B replay
checks the stored concept, the two quotes returned by the tool, and the reply
in a fresh chat three simulated days later. At seeds 71 and 72 Aiko chose
concept recall for all six changes, including a polite question that revised
the request. When printing lyrics was an addition, an empty concept lookup
pointed her to the original messages. She chose ordinary recall and named
both requests. All eight replies preserved the
distinction between what the user asked for and what Aiko had actually done.
Longer correction chains, ambiguous topic changes, and ordinary use remain open.

**Priority: first. Effort: medium. Owners: L24/L49/L50/L52 and existing recall.**

Introduce a bounded, read-only evidence projection, starting with
`RagRetriever.recall_concept`. Return stable claim/source IDs and revisions,
subject, source authority (testimony, observation or inference), observed/event
time versus recorded time, and a short support excerpt. Include applicability,
known supersession, support validity and independence/coverage summaries when
available; preserve `unknown` for legacy or traversal-limited lineage. Read
concepts through `ConceptView`; do not create another truth store.

Use two depths: a compact claim with one usable basis for ordinary context, and
on-demand expansion of one selected claim. Keep selection reason separate from
support and mechanism. The stored rationale is an interpretation, not an extra
observation. A source reference makes inspection possible; it does not prove
the excerpt entails the claim. Bound nodes, bytes and tokens, including the
existing `all_evidence` escape from the snippet-count cap. Follow narrative-time
formatting, without baking shifting relative ages into durable evidence records.

**Acceptance:** two paraphrases of one source retain one support group; a
corrected/deleted source cannot certify the old conclusion; equal wording about
different subjects stays distinguishable. Recall can explain the recorded basis
using actual retrievable IDs, and returns explicit insufficient/unknown support
without inventing it. Preserve existing tool parameters or version compatibly.
The default T3 token budget must not grow to accommodate the new representation.

### RS3. Select a sufficient working set for the current question

**13 December, version 3 stays in shadow.** All 18 fictional
`scripts.concept_lead_replay` comparisons matched the expected lead,
membership and spend ceiling with local Qwen embeddings. The new
subject displaced scheduling when the gift arrived. A joke yielded to
bedtime despite a common boundary. Five turns kept no old detail and
one kept just its boundary. Repairing bicycles matched fixing bikes.
A separately supported practice beat an old relative promise. A supplied
first-level attribution principle led on bylines and yielded on
paper colour. Only the missing cyanotype detail triggered a walk.
Compare ordinary version 3 receipts for unnecessary silence, paraphrases,
prefix churn, renewals and actual carry before considering any live use.

**13 December, version 2 sample reviewed.** [73 comparisons](../reviews/cognition-2026-12-13.md#shadow-ranking)
showed 52 different leads, no extra walks and no actual reuse. Keep this
in shadow for subject changes and cases where nothing older helps.

**December concept shadow pilot.** The
[concept integration guide](../../docs/concept-integration.md#reviewing-the-t3-concept-selection-pilot)
covers the live-pool rerank, graph-seed comparison and RS7 follow-up reuse
trial. Review changed and unchanged turns under the same flexible budget
before considering a production change. A shadow selection never counts as
an exposure or as evidence that the actual reply would have improved.

The first 53 ordinary comparisons (December 5, one session) ran 53 extra
graph walks. Only three changed membership, and all three introduced the same
unrelated software-upgrade concept. Version 2 reserves boundaries while letting
the current subject take first place, limits carry on subject changes, and
requires an uncovered detail with a new graph path before searching.
In `python -m scripts.concept_lead_replay`, all six fictional comparisons
selected the expected lead within the live flexible budget. Sketch depth led
even with a distracting reference to a desk. A joke survived a bare follow-up
and yielded to quiet company at bedtime. Only the cyanotype question triggered
an extra walk, which retrieved the missing rinsing detail. The ordinary
version 2 review above separates everyday relevance and cost.

**24 Oct source review: open proposal.** Existing implementations are foundations, not closure of this experiment. The source-linked first slice and acceptance checks below remain the missing work; no new implementation or model measurement was found for this proposal in the reviewed checkout.

**Priority: second. Effort: medium-large. Owners: L23/L51, K97/K101, P43/P52.**

Begin as an offline shadow selector over existing candidate pools. Use the latest
user request and a fresh compatible working-set goal to resolve short follow-ups.
Separate query projections for known subject/goal and a missing premise; never
use a tentative hypothesis as a confirmed retrieval fact. The latest correction
and authoritative state override stale observer notes. Reuse the existing turn
embedding/prefetch where valid; a second query must have its own explicit budget.

Select for answer needs: current observations/constraints, a directly relevant
claim, its necessary support and material counterevidence. Penalize redundant
roots or content already sufficiently present in the current working set, while
retaining genuinely independent observations. Preserve explicit boundaries and
critical constraints. Keep ordinary companion turns valid without a task frame.
Compare against the cheaper alternative of reducing existing caps.

Use ordinal marginal-utility rules initially, not a purported calibrated score.
Stop when further candidates add no needed basis; do not fill every available
slot for its own sake. Reserve candidate diversity only when it helps the live
question, and diagnose source-score calibration before retuning global weights.

**Acceptance:** irrelevant but similar memories stay out; a user correction and
a decisive opposing observation survive. A short "why that one?" can recover
its referent without reopening an old task. An unanswerable query stays uncertain.
Improve RS1 grounding at equal or lower total context, with no additional LLM
selector call. Existing P52 continuity remains the comparison baseline.

#### RS3 follow-up. Recall the particular episode the turn needs

**Status: Ordinary chat pilot.** The [18 November review](../reviews/grounded-cognition-review-2026-11-18.md#4-test-the-experience-in-a-conversation)
found that a precise source can coexist with nearby interpretations, generic
style claims and an undefined referent. The reply needs a detail from the actual
episode, including what changed or remains open.

- Compare existing selection with an offline episode-first selector at the same
  budget. Match the referenced person, activity or object and its latest relevant
  state before using similar themes. Bring one source-backed anchor plus its
  material condition, outcome or correction. Reuse the existing media-thread,
  working-set and source receipt paths. Let repeated representations of the same
  evidence share one slot when they add no different information.
- Keep recollection, inference and virtual experience in their own voice. Use
  the detail quietly when it helps. If no reliable match resolves the reference,
  ask one narrow question when it matters or leave the reference tentative.
  Avoid cueing a callback just because topical material exists.
- Run matched contrasts across corrections, similar episodes, user/Aiko roles
  and real/virtual framing. Record whether the failure was capture, candidate
  selection or reply use. T5/L55 own comparison and ordinary-use checks. Keep
  outcome quality separate from lexical echo and conversation length.

**Acceptance.** A later reply resumes the right show's progress, retains a
partly successful repair's remaining problem, and adapts to a corrected signal.
An unrelated turn stays on topic and an ambiguous referent receives proportionate
uncertainty. No extra synchronous memory-selection call is required.

**22 November replay.** [Run the isolated comparison](../../scripts/episode_recall_replay.py)
with `python -m scripts.episode_recall_replay --seed 53` or `--seed 54`.
The replay supplies a fixed ranked candidate pool and one memory slot per arm.
The episode selector checks the stated object context, owner, domain and source
revisions, then includes the reported action and qualified result. A current
correction replaces the old result. A tied or stale episode yields no assertion.
The prompts share a character ceiling. The ranked positive prompts were 33 to
51 tokens longer. This exercises selection and wording over a controlled pool.
Show progress and naturally retrieved candidate coverage remain unmeasured.

On the configured local `baytout3/qwen3.5-uncensored:9b`, the episode arm
preserved the correct action and outcome in all six positive replies across
both seeds. The ranked arm used a different object in four replies and gave
the old, corrected outcome in two. The episode arm avoided unrelated callbacks
in both control turns. In the ambiguous case it withheld both sources, but the
model invented earlier actions in both runs. Adding an explicit ambiguity note
produced a clarifying question twice. One reply still invented the possible
settings. The [separate clarification replay](../../scripts/clarification_replay.py)
now checks the normal reply's bounded question with that ambiguous evidence.

**Ordinary chat replay.** [Run the isolated chat path](../../scripts/episode_chat_replay.py)
with `python -m scripts.episode_chat_replay --seed 53` or `--seed 54`.
The replay uses real local embeddings, SQLite, LanceDB, the chat prompt and the
streamed reply. All five checks passed on each of seeds 53 and 54 with local
`baytout3/qwen3.5-uncensored:9b` and `qwen3-embedding:0.6b`. The model asked one
question for the ambiguous fan, recalled its partial repair after the user
named it, used the purifier correction, answered the new topic and requested
the history comparison by topic. The ordinary chat path uses the existing
retrieval pool and context reservation. Wider phrasing and ordinary use remain
open.

The follow-up replay reproduced the “Did that fix it?” loop even with the right
episode selected. A second clarification could also lose the original question.
The chat path now carries the original question through consecutive
clarifications and pairs it with the user's identification after a verified
match. The expanded replay checks both fan outcomes and an identification that
still leaves the reference ambiguous. All 12 checks passed on each of seeds
53, 54 and 55 with the same local 9B model and disposable data.

**3 December show-progress follow-up.** Before the change, Aiko could quote a
halfway correction while the media thread still marked the episode finished.
The thread now retains the stated position across chats. The isolated
[show replay](../../scripts/show_progress_replay.py) checks four histories
through the normal reply path, with the local 9B model and seeds 71 and 97.
All eight replies and saved positions matched the reported finish, halfway
correction, later plan or later confirmed finish. The unfinished cases kept
the resume point inside that episode. A storage test also lets the original
correction fall out of the four-exchange discussion window. Some replies
still added a recap offer or asked whether the listener had since finished.
Wider phrasing, conversational timing and ordinary use remain open.

**Timed stopping points.** A correction such as “I paused 12 minutes into
episode 4” previously left the old finish in place. The media thread now
retains the reported minute across chats. A 12-minute break during the
episode leaves the prior bookmark intact. The show replay covers both
histories alongside the four earlier ones. All twelve replies and stored
positions matched on seeds 71 and 97 with the local 9B model. Some replies
still described being mid-scene or suggested rising tension without scene
evidence.

**Scene at a bookmark.** The show replay now asks both where the viewer
paused and what was happening there. With the timestamp alone, Aiko gave
the position and acknowledged the missing scene when asked. With the
viewer’s follow-up about a clockmaker folding a red map, she recalled both
the bookmark and that event. A follow-up asking whether the clockmaker was
folding a map left the event open. All eleven cases passed on each of seeds
71 and 97 in disposable chats with the local 9B model. Ordinary use remains
open for review.

**Checking a possible finish.** A first-person question could overwrite a
partial bookmark. Even after preserving the bookmark, the local model could
agree with the suggested finish. Direct checks about a particular episode or
chapter now use the existing practical-answer path. In the show replay the
same question elicited the last partial position, confirmation of a finish,
or an acknowledgment that no finish was recorded. A subsequent chat kept the
minute mark after the question. All fifteen cases passed on seeds 71 and 97.
The three direct checks read the record without another model call.

**Everyday repair questions.** The episode chat replay also asks “Do you
remember how it turned out with the bedroom air purifier?” Before the
change the reply attributed the repair to Aiko and repeated the superseded
result. On “Did that do the trick?” it chose one of two rattling fans and
invented how long it stayed quiet. The same retrieval path now uses the
named subject for the first question and carries the second question through
clarification. The replay checks the source message IDs as well as the
corrected clicking report and the extractor fan's remaining hum. A new
ceiling-fan advice question stays on the ordinary reply path. That reply
can still mention earlier repairs. All 16 normal-turn checks passed on seeds
53 and 54 with the local 9B model, repository settings and disposable stores.
Ordinary-use review remains open.

**New problem after a similar repair.** The episode chat replay now keeps
the old extractor repair visible in three ceiling-fan turns. The baseline
recited both old fans on a shared rattle and suggested the ceiling fan might
still hum when asked about the extractor repair. The first-check reader now
grounds its advice in the current report. It can leave the earlier repair
unspoken, use it when the same part or condition matters, or answer a direct
comparison. Replay checks the symptom alone, a visibly backed-out mounting
screw and an explicit invitation to compare. On seeds 53 and 54 all 18
checks passed each time. Aiko left the old repair unspoken in the first
two turns and connected the earlier screw tightening to the new clue when
asked. Ordinary conversation remains the check on how often a comparison
feels worth mentioning.

### RS4. Admit optional cues jointly with their handling

**24 Oct source review: open proposal.** Existing implementations are foundations, not closure of this experiment. The source-linked first slice and acceptance checks below remain the missing work; no new implementation or model measurement was found for this proposal in the reviewed checkout.

**Priority: second. Effort: medium per family. Owners: K92/K93 and P43.**
The 4 December performance review consolidated P50 here. Check the essential
handling at exact fit and on omission for each new family. P31 tracks the
separate cache and prompt-size decision for frequently rendered handling notes.

Extend the existing six-block optional-choice pilot one family at a time.
Collect non-mutating candidates carrying purpose, grounding, expiry, floor-taking
cost and essential handling before rendering/claiming them. Distinguish evidence
the reply needs from discretionary material Aiko might bring up. A cue being
relevant or high-substance does not make its suggested action mandatory.

Keep the user's question, owed repair, authoritative state, delivery constraints
and permission rules protected. Choose at most one discretionary conversational
move in the pilot; omit competing optional instructions from final assembly.
Select each retained cue and its essential handling as a bundle. Compute the
decision from a provisional evidence selection, then finalize within budget;
avoid a circular sequence where stance requires T3 but T3 depends on an already
committed stance. Keep resulting render order within declared lifetime tiers.

**Acceptance:** a correction plus a curiosity plus a callback produces the
needed repair without two competing topic changes. An overflow retry or preview
spends no omitted cue. Reducing optional tail content demonstrably releases
capacity for necessary evidence/history. A quiet turn can select no optional
move. Compare expression/naturalness, not a target increase in cue consumption.

**3 Dec follow-up implemented.** The real assembler reconciles hunch questions
and tension cues against this turn's complete evidence by source ID before
stance selection. In the two-turn walking example the complete hunch kept the
question queued. Clipping the evidence on the next turn allowed that same
question to surface. The broader RS4 admission pilot remains open.

The same pilot now covers quiet curiosity and follow-ups to an answered shared
interest. Isolated prompt tests cover two distinct curiosity seeds, insufficient
handling space, an unrelated preview, a real topic change, and a declined cue
whose text matches a correction. Ordinary conversation can still tell us whether
the admitted suggestions sound natural.

**3 Dec budget follow-up.** A pooled search excerpt or dated personal
reflection now waits when its source guidance cannot fit alongside a
correction. With one character less than required, the fictional assembly
kept the cue queued. At the exact fit, a preview showed the cue and a
subsequent accepted turn counted it once. An ordinary origami thought in
the same idle slot carried no search guidance. This checks prompt admission
and accounting. The broader natural-conversation review remains open.

**Direct research questions, initial finding.** In an isolated two-arm
chat replay (local 9B model, seed 71), Mira asked when a fictional bell was
cast and how Aiko knew. Given the museum excerpt, Aiko used its 1846 date
and attributed it to a search result. She also proposed remembering the date
without its qualification. With the excerpt withheld, she invented 1892,
a blacksmith and archival sources. That replay assembled the prompt and
decoded chat directly.

**Normal-turn follow-up.** `python -m scripts.search_answer_replay --seed 71 --no-extractor-thinking`
uses the local 9B model for tool choice, the reply and extraction, with a
fictional search provider and separate SQLite stores. Before the fix the
registered search tool received zero queries, and the turn invented an
1892 casting date and saved a personal interest. The corrected turn quoted
the museum's 1846 excerpt. One knowledge row retained the passage and its
source URL. A 1908 restoration record supported only the restoration and
left the casting date open. The delayed extractor had also treated the
lookup question itself as a personal event. Empty, failed and unavailable
lookups now left both the casting date and personal memory store empty.
With the tool disabled and an earlier label supplied by Mira, the reply
credited Mira's message and her literal statement was traceable to that turn.
An independent atlas question kept the catalogue's “probably” and “around
1910” in the reply. A reasoning-enabled extraction on the failed-provider
case hit its token limit. The replay checks the extractor's finish reason so
a truncated proposal cannot count as a completed memory check.

**3 Dec local chat replay.** `python -m scripts.optional_story_replay --seed 71`
and seed 97 exercised the real assembler and cue pool with the local
`baytout3/qwen3.5-uncensored:9b` model and fictional SQLite histories. All six
pivot replies followed Mira's news about her sister's pigeon. The shared-interest
cue expired on a clean pivot, while the two mixed handoffs still admitted it
because the opening sentence mentioned the theatre. Neither mixed reply used
the cue. The four stay replies added a visual or narrative idea for the boat
scene. One suggested a distant silhouette and another considered what the boat
was waiting for. Some pivot replies asked whether the sister filmed the event
after Mira said she had sent a video. Its existence was established, its
authorship was open. These are two decodes of one fictional occasion.

**Shared-item follow-up.** The same replay's `--sharing` section now pairs
missing and explicit credits. On local `baytout3/qwen3.5-uncensored:9b`,
seeds 71 and 97 each completed nine fictional turns. All four video replies
accepted the recording and followed the bird story. Neither reply to the
sender-only account assigned the camera to the sister. All ten direct credit
answers kept the photographer or recipe creator open when unnamed and used
the explicit photographer, recipe creator or voice-note recorder when given.
Both train replies treated the recording as prospective. Conversational
embellishment still needs ordinary observation: one sketch reply introduced
fish-shaped cookies, and one video reply shifted from the sister to “you.”
The replay checks conversation, without writing the generated replies to memory.

### RS5. Commit T3 accounting from complete final evidence bundles

**3 Dec: partially implemented.** Memory entries have source-specific clipping
receipts. Memory use, concept and hypothesis habituation, and post-turn source
snapshots publish only for the accepted assembly. Isolated checks cover a
clipped memory, identical memory wording, preview, overflow retry and an
accepted empty region. The final region now fits complete entries, including
their shared framing and supporting clauses, and skips oversized entries while
continuing through the selection. Hunch and curiosity answer matching now
separates reply-level delivery from presentation of the question itself.
Tests cover a played greeting, an interrupted question, and a late receipt
during a failing next turn. General item-level expression and delivery
accounting across the rest of the retrieval sources remains open.

Public knowledge now uses the complete memory entry's identity and source
qualification when reconciling retrieval with the separate grounding prompt.
A similar chat quote, another record with the same wording, a different source
label, and an entry omitted during packing all preserve the grounding bullet.

**Priority: first foundation, before learned selection. Effort: medium. Owners:
P43/G6, L37 and K99.**

Render candidate bundles before final packing, with their real header,
qualification and essential-support cost. Fit complete bundles or use a defined
short form; avoid cutting a disclaimer or an evidence clause in the middle.
Stage T3 memory-use and concept-habituation effects until final assembly inclusion,
extending the covered pooled-claim pattern rather than introducing a second
transaction framework. Track attempted selection versus final inclusion explicitly.

Attach content-free item receipts to the existing turn/attempt lineage. Preserve
separate statuses for included, semantically used, generated, presented, audio
played and delivery unknown. Aborted/failed provider turns must not become
successful expression or new corroboration. Preview/retry state must not leak
into the next real turn. This extends current accounting; it does not require
rewriting historical ledgers or pretending old unknowns can be recovered.

**Acceptance:** deliberately under-estimate a long digest and force clipping:
every recorded included item is complete in the final prompt, omitted items do
not accrue habituation/use, and required uncertainty survives. Repeat with
aggressive reassembly, preview, provider failure and an interrupted utterance.
Existing cue and delivery receipts retain their distinct meanings.

### RS6. Trial a bounded automatic reasoning tool before speech

**24 Oct source review: open proposal.** Existing implementations are foundations, not closure of this experiment. The source-linked first slice and acceptance checks below remain the missing work; no new implementation or model measurement was found for this proposal in the reviewed checkout.

**Priority: experiment after RS1/RS2. Effort: medium-large. Owners: K96/K101,
L51/L53 and the existing tool pass.**

Add one proposed read-only `reason_about` tool, with fixed schema text describing
what it does, when it helps and its synchronous budget. Register it per turn and
declare a separate known family in `_TOOL_FAMILY`. Do not widen K101's strict
premise-recall allowlist. Cheap gates may expose it for an explicit reasoning
request or a fresh, evidence-linked material conflict/unresolved inference.
Length, a question mark, a fired cue or the word "why" alone is insufficient.
No new model call is needed just to decide whether to expose the tool.

The model chooses it through the existing tool decision, retaining
`respond_directly`. The handler receives the current question/constraints and
the RS2/RS3 evidence packet, not the entire inner-life prompt. Its result is a
small typed decision aid: conclusion, cited basis, key uncertainty, at most two
alternatives and one discriminating next check. It may say insufficient evidence.
It returns conclusions and support, not private chain-of-thought, durable memory
or a prepared spoken message. The final chat pass owns Aiko's voice.

**Initial offline envelope, to tune with RS1:** one handler inference per turn,
at most 2,000 input tokens and 512 total generated tokens under the provider's
actual token semantics, with a two-second end-to-end deadline including queue
wait. These are experimental ceilings, not claimed sufficient production defaults.
Count the preceding tool-selection call and final reply as well. Return to the
substantive stream after this result, without another selection round just to
inspect it. Enforce the one-call limit across duplicate calls in a tool batch.
No recursion, nested tools, iterative self-critique or silent extra tool rounds.
Discard results after interruption, session/topic change or source revision. Late results cannot
edit already spoken text. Deadline failure returns an explicit no-result status
so the reply can acknowledge uncertainty or defer through existing tasks.

Compare three separately budgeted arms: (a) selected context alone, (b) selective
per-call reasoning effort on the existing reply, (c) the tool plus normal reply.
A small worker packet and a main-model call reusing the exact prefix are
different cost/quality hypotheses; cache reuse does not make extra generation
or queue contention free. Use existing provider clients/gates and routes.
Do not enable all mechanisms together or change K96's post-reply role.

**Acceptance:** triggered hard cases improve grounded decisions beyond the
cheaper arms; ordinary chat adds zero reasoning calls. Enforce total token and
wall budgets, cancellation, stale-source guards and no hidden-note speech leaks.
Demonstrate acceptable useful-audio p95 in voice and typed mode before active
automatic use. Start disabled/shadow; heavier investigations use the existing
task lane and approval rules rather than blocking speech indefinitely.

### RS7. Reuse stable evidence without freezing stale conclusions

**24 Oct source review: open proposal.** Existing implementations are foundations, not closure of this experiment. The source-linked first slice and acceptance checks below remain the missing work; no new implementation or model measurement was found for this proposal in the reviewed checkout.

**Priority: measure alongside RS1; rollout after RS3. Effort: medium. Owners:
P44/P52 and prompt-cache infrastructure.**

Give unchanged evidence deterministic serialization: stable IDs/order, bounded
qualifications, semantic revisions and existing banded strengths. Reuse a small
topic working set while its question and source revisions remain compatible;
rotate on a meaningful subject change rather than incidental score jitter.
Do not rewrite its text every turn to restate ages, retrieval scores or selection
explanations. Preserve narrative-time helpers and refresh time-sensitive claims
when their validity changes. Reuse must not suppress new decisive evidence.

Invalidate on correction/deletion/supersession, dependency failure, applicability
or world change, model/embedding identity where relevant, user/session switch
and changed retrieval intent. Include tool/document revisions and bounded TTLs
where no event hook exists. The model's own confidence/utility must not certify
that a cached packet remains true.

Keep stable tool descriptions and epistemic rules in their existing contracts;
variable evidence/reasoning results use T3, the existing T6 situation block or
tool results according to lifetime. Do not move all retrieval into T0 or append
a second copy of it. A new block still needs tier registration and, if it steers,
an explicit stance decision. Stable late text cannot recover a prefix already
broken earlier; test complete requests and provider breakpoints, not just blocks.

**Acceptance:** same-topic fixtures reuse unchanged bytes; an immediately
corrected premise is absent on the next assembly, including warm caches. Report
absolute uncached tokens, total spend/inference and useful-audio latency alongside
cache percentage. Include cold start, changed schema subsets and provider cache
misses. Do not claim savings from old P44/P52 cohorts or local hashes alone.

### RS8. Compare explanations through discriminating evidence

**17 Dec, private hypotheses.** The first review sometimes selected
the right observation while substituting a different actor or adding
a goal. The proposal call now starts afresh from the open sources.
It asks what the person might have noticed and what else about that
moment could have mattered. Admission checks both readings for
invented precision, unobservable claims and restating the source.
This keeps the existing two stages and the option to pass.

In [the local worker replay](../../scripts/hypothesis_proposal_replay.py)
the original questions assumed clutter, a missing quality in a song
or an acoustic change. At 71 the three menu variants asked about the
layout change itself. The mixed batch kept Aiko in the listener role.
In eight shorter cases at 127 the worker kept five guesses and
cached three passes. A fresh verse example explored the change of
pace and passed when the reader explained the rhyme.

**Still partial.** At 127 all three full menu questions stayed open
but one draft speculated about two layouts the source never described.
Two short music drafts asked what felt different
without evidence of that feeling. One alternative invented a recording
engineer. A crowded hall also invited an assumption about noise.
Compare speaker roles and assumed experiences in future drafts.
Measured private proposals only. No ordinary conversation or cue
delivery claim.

**December 11, repeated trials.** In the isolated preview replay
(`scripts.preview_hunch_replay --repeats --followup`, local 9B seeds 98
and 198), both original readers accepted the first half of a “sometimes”
report as support for one cause. An instruction alone could also make two
equivalent quick results seem inconclusive. The final paired replay passed
all seven cases per seed for both reply and stored assessment. It kept the
original hypotheses, predictions and source ID, let agreed trials favor
one cause, and distinguished alternating results from a corrected reading.
Broader non-timing trials still rely on the model's interpretation.

**8 Dec pilot.** A fictional poster preview was slow, and the same studio had
previously had network trouble. When the original poster stayed slow offline,
Aiko favored a local rendering delay. When it opened quickly offline, she
favored a network delay. Opening a different poster quickly had wrongly
settled the question. The reply and the situation worker now keep that report
with its source message and leave both explanations open.

The [paired local replay](../../scripts/preview_hunch_replay.py) gives both
arms the same earlier memory and proposed test. It checks the spoken judgment,
whether the result applies, and the source retained by the worker. Choosing
a test is now piloted below. Evaluating RS2 support sets remains open.

**9 Dec follow-up.** With `python -m scripts.preview_hunch_replay --followup
--guided-only`, local Qwen 9B at seed 71 lost the result in all three
observer runs when the report ended with an interpretation question. After
separating the closing question, all three replies and stored results agreed
with the test conditions. The changed poster stayed inconclusive. The full
message remains the source of the observation.

**Historical evidence control.** Add `--retrieve` to that command to run
each case twice with a disposable SQLite database and LanceDB index. The
regular context selector searches two distractors and, in one arm, the
spring network incident. At seeds 71 and 97, local Qwen 9B with Qwen3 Embedding
0.6B surfaced the old memory in all six present arms and none of the
absent arms. All twelve replies and worker receipts matched the new evidence.
This tests retrieval into the assembled context. The comparison classifier
itself receives only the frozen predictions and current report, so these
results do not measure free-form reasoning over conflicting memories.

**9 Dec check selection pilot.** [Replay](../../scripts/check_choice_replay.py)
starts with a question and a searchable fictional archive. The earlier test
is no longer supplied in this trial. Free-form proposals sometimes changed
both the device and the connection or reversed the meaning of a positive
result. The existing opinion reading now chooses between two offered checks
or an explanation. The selected check carries its own predictions into
the normal situation observer. This is bounded selection. Novel checks,
other technical families and RS2 support sets remain open.

At seed 71 on local Qwen 9B, all seven two-turn trials matched the
predictions saved before the result. Run the module with `--outcome yes`,
`--outcome no` and `--outcome changed` for the preview and microphone.
The first choice was an offline copy or a local recording. A different file
or microphone left both explanations open. For the seventh trial use
`--case image --outcome yes`. The user ruled out opening the image. An
initial version missed that limit, so the menu now excludes the unavailable
method. Aiko chose to check download time alone and correctly interpreted
a slow transfer. Only the user's later message supplied the result.

In the paired first turns the original replies produced no retained pair
for either technical question. Both guided turns did. With only total time
and no more tests allowed, Aiko explained that both stages contribute to
the total. The observer rejected that turn's successor field, so this is
reply evidence only. A poster color preference stayed in ordinary chat.

**9 Dec generated samples.** Aiko can now choose one input and invent
the sample for a repeatable comparison. The app derives both predictions
from the swap. Early replays pulled in an unrelated print job, proposed
changing pressure and reversed two reports of a disappearing symptom.
The proposal now describes only the action and sample. The turn and
observer share the same reading of explicit swap and symptom reports.
An invalid sample leaves the question open.

Run `python -m scripts.check_choice_replay --case pen --case font --case stamp`
with each of `--outcome yes`, `--outcome no` and `--outcome changed` at
seed 71. Repeat with `--case brush --seed 97` for a fresh case with
different report wording. Local Qwen 9B and Qwen3 Embedding 0.6B passed
12/12 isolated two-turn comparisons. The replies and stored results
agreed, preserved the original predictions and cited the later user
message. All four changed setups left both causes open.

Without `--outcome`, the three seed 71 guided samples retained three
prediction pairs. The ordinary pen turn brought in unrelated recycled
labels and the stamp turn requested clarification. Neither retained a
pair. The ordinary font turn hit the 320-token cap and was incomplete.
In `--case no_trial` the guided reply respected the limit while the
ordinary reply suggested a comparison. The guided observer rejected an
unrelated successor field, so count only the reply for this control.
This tests single substitutions in a bounded vocabulary. Other causal
structures, less explicit reports and RS2 support sets remain open.

**9 Dec comparisons across domains.** The same opinion read can choose
one factor that differed between past examples and a third detail worth
matching. No catalogue of activities or extra model call is required.
Early attempts treated departure time and the time we left as independent.
Even an explicit synonym judgment failed. Shared terms now prompt a
clarification. Distinct factors with shared wording can trigger it too,
and synonyms without a shared term still depend on the model.

Run `python -m scripts.check_choice_replay --case laundry --case commute --case baking`
with each of `--outcome yes`, `--outcome no` and `--outcome changed` at
seed 71. Repeat with `--case sewing --seed 97` for the held-out comparison.
Local Qwen 9B and Qwen3 Embedding 0.6B passed 12/12 isolated two-turn
trials. Aiko chose water hardness, traffic, humidity and thread tension
as details to compare. The replies and stored decisions agreed for
persistence and disappearance. All four reports that the additional
detail differed left both explanations open. These reports explicitly
name the conditions. They test direction and retention, not whether the
chosen control rules out other causes. Traffic, for example, might itself
be a consequence of departure time.

In paired first turns at seed 71, the three guided comparisons retained
both predictions and none of the ordinary turns did. The ordinary commute
reply picked up an unrelated studio network incident. With `--case limited_load`
the guided reply left both causes open. With `--case overlap` it asked
what distinguishes the descriptions. Neither control saved a prediction pair.

**9 Dec clarification follow-up.** Run the same replay at seed 71 with
`--guided-only --case heights --case cycles --case nested --case overlap`.
Previously all four asked for clarification. Local Qwen 9B now compared
chair and desk heights and wash and rinse temperatures. It still asked
about route versus bus route and departure time versus the time we left.
All six two-turn trials for heights and cycles passed with persistence,
disappearance and changed controls. Parallel names with one contrasting
word now go to the model, which can still abstain. Parallel synonyms can
still fool it and distinct terms with more than one difference can still
prompt a clarification.

**Priority: later vertical slice. Effort: medium-large. Owners: L53/L54, L51/L52
and K101.**

Pilot one low-risk troubleshooting workflow using the existing working model.
For a selected explanation retain its necessary premises, a plausible alternative,
different predicted observations and the smallest safe check that separates them.
Use RS2 support sets as provenance; they do not themselves prove the proposed
causal mechanism. A derived concept, its cluster digest and its originating
memory are not three independent confirmations.

Choose among answering from existing evidence, bounded recall, an authorized
deterministic tool, one necessary clarification or leaving uncertainty unresolved.
Prefer a check that changes a decision over another similar memory. Keep
predictions made before a result distinct from explanations generated afterwards.
Hypotheticals and reasoning-tool results stay local until ordinary, independent
memory admission; tools cannot authorize their own suggested external actions.

**Acceptance:** synthetic slow-render scenarios with the same old "network is
slow" memory but different offline/online observations yield different next
checks. Evidence that falsifies the network explanation changes the conclusion;
it does not trigger a longer defense of the same claim. When no available check
would change the answer, Aiko can state the limit without manufacturing a task
or a new cue. Evaluate via RS1 before expanding domains.

### RS9. Learn usefulness without rewarding repetition or confidence theatre

**24 Oct source review: open proposal.** Existing implementations are foundations, not closure of this experiment. The source-linked first slice and acceptance checks below remain the missing work; no new implementation or model measurement was found for this proposal in the reviewed checkout.

**Priority: after trustworthy inclusion/answer receipts. Effort: medium. Owners:
L37/L38/L44, F12/F17 and G5.**

Use the existing outcome spine and consumers, with source coverage explicit.
Separate whether evidence helped answer the current question from whether an
optional cue was welcomed, and both from whether a factual claim is supported.
An echoed sentence, a long next user message or fluent explanation is not an
independent truth label. Unspoken/delivery-unknown items cannot receive the same
negative credit as clearly presented but unhelpful material.

Start offline with item ablations, explicit correction retention and source-use
checks. Compare shared-root bundles as groups; a copied next-turn engagement
label cannot causally credit every surfaced item. Keep sparse and conflicting
feedback uncertain, preserve rare critical constraints, and bound any learned
ranking adjustment. Do not update durable concept confidence outside the L3
owner or convert successful reasoning-tool output into self-corroborating memory.

**Acceptance:** verbosity and repeated wording earn no extra usefulness; useful
unquoted evidence can receive credit; a social goodbye is not a failed recall.
A correction overrides a historically popular but unsupported explanation.
Report held-out quality and uncertainty before activating learned weights.

### RS10. Let two kinds of reasoning inform one answer

**13 December, narrow pilot.** In `scripts.combined_reasoning_replay`
(Qwen 9B, seeds 71 and 193), the original order asked for clarification
on all eight mixed requests. Reversing it gave scenes but missed the
earlier clue. The final combined pass used danger and safety correctly
in four scenes and omitted the clue in four late or other-work controls.
Some replies included process commentary. One bounded read, one ordinary
generation per scene, no private call. This replaces a fixed clarification
on some turns. The available and absent fallback controls kept the stated
assignment, qualifying only the latter, with no inference. Arithmetic and
story-only controls stayed separate. A judgment-only control still asked
which decision, mistaking a reference to the choice for another choice.
Keep broader arbitration, token/cache measurements and first audio open.

**Original trial.** “Given what we knew when we chose the ending,
what would you add to our station story?” A scene can respect the creative
brief and keep a later discovery out of a character's earlier decision.
An answer that merely evaluates the choice misses the request. An elegant
scene with knowledge from the future misses the constraint.

**Diagnostic.** [Assembly](../../app/core/session/prompt_assembler.py) tries
several practical checks only while guidance is empty. A
[PracticalAnswer](../../app/core/conversation/practical_answer.py) carries
guidance and an optional reply. RS3 considers which evidence fits. This
trial asks whether two *operations* on that evidence are compatible.
First instrument a fictional replay to record eligible checks, selected
guidance, direct answer, any [private read](../../app/core/conversation/opinion_read.py)
and the actual turn. Verify a collision or missed constraint before
changing selection. No claim that both checks already trigger on this wording.

**Small trial.** Compare current order, reversed order and one primary task
plus one qualified constraint. Pass only the latter's supported fact, scope
and source revision, never two complete instructions or two fixed replies.
Share one bounded source read. Keep permissions, corrections, user format
and real tool results authoritative. Fall back on missing or incompatible
evidence. Do not execute every checker in production.

**Test.** Vary when the clue became known, ask for only the scene or only
the judgment, and move the clue to a different work. Hold out a second pair,
such as a plan requiring both a fallback condition and a person's availability.
Compare both obligations in the delivered answer, irrelevant additions,
extra reads, input tokens, T3 prefix reuse, model calls and first audio.
Drop the change if the primary answer alone does as well, simple turns
regress or the combination needs an extra inference per turn.

## Pickup order and decision gates

1. **RS1 + RS5**, with a narrow **RS2 recall** improvement: establish trustworthy
   denominators and preserve evidence before optimizing the answer policy.
2. **RS3 and RS4**, separately: compare fewer relevant premises and fewer optional
   instructions at existing inference budgets. Measure cache effects with RS7.
3. **RS6**, only if remaining failures require inference rather than missing or
   poorly presented evidence. A negative result can justify using selected context
   or adaptive effort alone. RS8 starts as one L53/L54 experiment, not a dependency
   requiring completion of all reasoning research before any useful trial.
4. **RS9**, after reliable receipts and enough adjudicated examples. More surface
   frequency, hidden tokens or engagement cannot substitute for grounded replies.

For implementation, run focused regressions and the affected-test selector under
the repository's managed runner, plus required lint for code changes. Reuse
existing context-budget, recall, prompt stability, tool-pass, situation, provenance
and delivery tests; add behavioral model evaluations separately. Do not run the
whole suite for this documentation pass. Each slice needs an independent disable
path, measured comparison and an explicit decision to expand, revise or stop.

## Existing proposal owners

- [Concept reasoning roadmap L49-L55](concepts.md#reasoning-follow-up-from-associations-to-revisable-explanations)
  and [integration contracts](../../docs/concept-integration.md).
- [K92 stance](patterns.md#k92-conversational-stance--one-decision-per-turn-not-ten-permission-slips),
  [K96 second thought](patterns.md#k96-one-shot-per-thought--in-turn-deliberation),
  [K97 working set](shipped/audit-2026-10-24.md#patterns-k97),
  [K100 evidence admission](patterns.md#k100-evidence-bound-memory-admission) and
  [K101 premise routing](patterns.md#k101-route-an-unresolved-premise-to-a-bounded-next-step).
- [P43 arbitration](perf.md#p43-105-blocks-no-arbitration----replace-the-aggressive-denylist),
  [P50 handling](perf.md#p50-the-persona-hoist-has-no-cap-and-it-is-the-second-largest-block),
  [P52 concept volume/continuity](perf.md#p52-t3-spends-85k-charsturn-on-30-concept-lines-it-never-repeats)
  and [G6 attribution](workers.md#g6-per-provider-decline-attribution).
- [T5 evaluation](testing.md#t5-llm-behavioural-eval-suite-separate-track-not-a-ci-gate)
  and [P24 useful-audio latency](perf.md#p24b-measure-end-of-user-speech-to-useful-audio-not-just-ttft).
