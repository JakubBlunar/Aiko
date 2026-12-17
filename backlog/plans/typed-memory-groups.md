# Overlapping memory groups for recall and reasoning

**Proposal · 16 December 2026 · replay first.** Keep one primary similarity
cluster per assigned memory. Allow zero or more additional groups, including
several of the same kind. A group answers “which accounts should I consider
together?” A concept expresses what Aiko thinks those accounts mean.

## What this would change in conversation

Imagine four messages spread across weeks.

1. “I’m making a tactile map so Nana can find her way around the garden.”
2. “We tried raised dots at the gate. Nana could feel them through her gloves.”
3. “I used those same dots on the greenhouse map too.”
4. “Nana said the dots on the garden map were hard to distinguish in the rain.”

The second account could belong to the garden project, the particular gate
test, and a comparison of tactile markers. The third belongs to **both**
projects as a reference to the first design and an action on the second.
It supplies no test result for the greenhouse. Keep “we” unresolved if the
conversation doesn't identify the participants.

| Later turn | Useful evidence | What stays open |
|---|---|---|
| “Why did I start the garden map?” | The original aim | Whether Nana can navigate with it |
| “How did those dots work out?” | Feeling them through gloves and difficulty distinguishing them in rain | Whether conditions caused the difference, whether both reports describe the same test |
| “Did we test them in the greenhouse?” | The second map used the design | Testing there and who participated |
| “I’m labeling the new drawers.” | Aiko might think about distinguishing markers by touch if that matters here | Whether the old solution fits or is even worth mentioning |

The last case is the cognitive payoff. Aiko can notice a distinction between
**detecting a marker and telling markers apart**. She can consider that as
a possible connection without learning a universal preference or delivering
unsolicited advice.

## Where the current design helps and where it stops

- [SQLite assignments](../../app/core/infra/chat_database.py) use memory ID
  as the primary key. [TopicGraph](../../app/core/conversation/topic_graph.py)
  keeps one assignment and centroid contribution per member. Its coactivation
  modes already find clusters that often appear together. Co-occurrence alone
  cannot establish that two accounts concern the same object or occasion.
- [Ordinary topic expansion](../../app/core/rag/rag_retriever.py) starts from
  a strong hit and expands its dominant cluster. [Topic paging](../../app/core/rag/recall_reads.py)
  selects one of up to three matches. A useful answer can land outside that
  neighborhood even when both memories were captured well.
- [Existing evidence profiles](../../docs/longitudinal-memory.md#topic-evidence-profiles)
  and concept synthesis already account for provenance and can pair plans
  with reports. [Project purpose](../../app/core/conversation/project_purpose.py)
  and [occasion recall](../../app/core/conversation/occasion_recall.py) handle
  specific requests. Compare against these routes before adding another one.
- The [recent digest checks](../reviews/topic-memory-quality-2026-12-16.md)
  held group membership fixed. They establish selection behavior within one
  topic. The size of the cross-topic recall gap is still unknown.

## Proposed kinds

Use a small registry modeled on [ConceptKind](../../app/core/concepts/concept_kinds.py).
Each kind defines its identity test, allowed roles, disqualifying evidence,
source checks and which questions it can help answer. The type belongs to
the group. A memory's contribution depends on its role within that group.

| Kind | What binds it | Example roles | Boundary |
|---|---|---|---|
| Decision or plan | One identified proposal, request or intention, with verified links to it | proposal, limit, acceptance, revision, cancellation, outcome | Liking a trial does not establish consent. A cancellation need not cancel the underlying aim. |
| Claim history | An explicit link to the particular claim being qualified | original, correction, changed preference, exception, counterexample | An exception can coexist with the original. Preserve the earlier wording for historical questions. |
| Occasion | Accounts identified as the same occurrence | account, retelling, added detail, disputed detail | Report time and event time differ. Ambiguous recurrence stays unresolved. |
| Project | An identified undertaking, possibly spanning many occasions | aim, proposal, attempt, constraint, artifact, result, reference | Completion, delivery, use and success are separate. One project can have several aims. |
| Particular person or thing | An explicit identity link, stable local ID or unambiguous supported reference | actor, recipient, object, owner at the time, mention | Sharing a name or description is insufficient. Seeing, borrowing and owning differ. |
| Comparison | A shared question or constraint that makes two experiences worth comparing | example, contrast, exception, unknown result | Start as a temporary view. Resemblance supplies no shared identity, causal link or proof of transfer. |

Treat speaker, subject, time, domain and access as filters across all kinds.
Avoid broad permanent groups for “everything about me”, “happy” or “ours”.
Attribution stays attached to the original evidence. Aiko's interpretations,
external facts, fictional scenes and observed events keep their own origins.

## How to build it

**Start with a read-only view.** Resolve one anchor and its directly linked
neighbors from [contextual relations](../../app/core/memory/memory_relations.py)
and [plan reports](../../app/core/memory/plan_reports.py). Carry the existing
relation and source revision in each result. Expose both directions so an old
plan can find its result and a result can recover the original aim. Mark partial
coverage explicitly. Missing links do not establish that nothing happened.

**Persist only if the pilot earns it.** A derived local index could give groups
stable owner-scoped IDs independent of cluster numbers, representative memories
and display names. Store kind, identity anchor, revision and lifecycle state.
Index memberships in both directions. Each membership carries memory ID,
role, supporting clause or receipt reference, source revision, and any
established event interval. Allow several roles when different clauses support
them. Keep competing or uncertain matches out of factual recall. Labels are
for navigation. Never duplicate a memory, write a group back as a new memory,
or embed the same note again just to file it.

**Handle change locally.** On edit, withdrawal, deletion or consolidation,
invalidate affected links and recheck evidence before use. Preserve valid
history when a preference changes. If a connecting statement disappears,
re-evaluate the affected group and allow it to split. Do not equate A and C
just because each resembles B. A geometric rebuild or rename should leave
independently supported links intact. No group can bypass memory-off, owner,
source visibility, expiry, historical or public-knowledge checks.

**Keep retrieval bounded.** Compare two branches from the same existing hit.
Try a single indexed hop only when a relevant role is missing or a result
could qualify the current answer. Start with at most two groups and eight
candidates total. Rank by direct evidence for the question, preserve material
exceptions, and spend the existing sibling budget. Collapse duplicate IDs
and overlapping source spans while retaining distinct clauses. If nothing
helps, keep the original selection. No extra chat model call, embedding, new
always-on prompt text, per-group digest worker or mandatory callback.
Profile reverse lookups before moving any onto a live turn.

**Let concepts interpret.** Give an existing proposer a bounded set of
original sources, including relevant contradictions. The proposer can decline.
Only the validated originals can support a new concept. Reuse
[dependency and lineage checks](../../docs/concept-integration.md) on the
chosen evidence. Count accounts, independent source groups and established
occasions separately. One message reached by three routes still contributes
one source. A concept may suggest where to look but cannot manufacture
independent support for itself through a group.

## Work in order

- [x] **TG1 · Measure the missed connections in replay.** Compare existing recall,
  direct traversal of already validated links, and a manually reviewed set
  of ideal groups on fictional histories. Record whether each miss came
  from capture, missing linkage, ranking, prompt budget or the final answer.
  If direct traversal matches the ideal groups, use the simpler approach.
- [x] **TG2 · Plan and claim histories.** Build the read-only view first.
  Test a rescheduled plan, an abandoned method with a surviving aim,
  a changed request and a context-specific exception. Include unrelated
  agreements that use the same words. Verify both lookup directions.
- [x] **TG3 · Recall in shadow.** Compare the chosen sources and what would
  have been displaced at equal budgets. Keep actual replies, retrieval
  credit, learned state, cue scheduling and cache prefixes unchanged.
- [x] **TG4 · Occasions across topics.** Extend the [L49 pilot](../personality/concepts.md#l49-follow-up-recognize-a-retelling-across-topic-clusters)
  with delayed retellings, distinct repeats and unresolved identity. Test
  revised and deleted linking messages. Count no new occurrence from a retelling.
- [x] **TG5 · Durable membership if needed.** Test reload, cluster rebuild,
  pinning and renaming, merge, split, source correction, account isolation
  and removal. Measure index size and incremental maintenance cost.
- [x] **TG6 · Projects and object identity.** Replay the maps, similar objects
  with different owners, a renamed project, two goals for one artifact and
  an actual transfer. Check that results do not leak across projects.
- [x] **TG7 · Learning from contrasts.** Compare the current concept proposer
  with the same proposer given selected original accounts. Test a genuine
  pattern, an exception, a reversal and one occasion filed several ways.
  Inspect stored support and later reconsideration as well as wording.
- [x] **TG8 · Optional associations.** Join the [L56 analogy work](../personality/concepts.md#l56-recall-an-analogy-across-different-topics).
  Test useful transfer, a changed constraint that defeats it, a superficial
  resemblance and a turn where staying with the new story is best.
  Keep spontaneous use separate from explicit recall evaluation.

**First release decision.** Use paired, held-out fictional histories in
isolated stores. Compare selected source IDs, missed qualifications, false
joins, duplicate support, final answers, token counts and p95 lookup time.
Repeat with ordinary extraction to expose missing receipts. Include cases
where the existing route already succeeds and cases where staying silent is
appropriate. Require a reproducible gain on cross-topic questions without
losing those controls. Block rollout on wrong-person joins, invented agreement,
unsupported recurrence, stale evidence or privacy leaks. Evaluate ordinary
use separately before changing concept confidence or proactive behavior.

## Additional kinds to investigate

These are candidates for the same read-only interface. Pilot them only if
they recover evidence beyond the existing specialized readers.

- [ ] **TG9 · Question and answer.** Bring the original doubt, answer,
  correction and any still-open part together. Test two similar questions
  about different people. A partial reply should retire only its own part.
- [ ] **TG10 · Method and result.** Compare trials of a way of doing something
  across different undertakings. Preserve the aim, constraint, action and
  reported result separately. A silent listener helping once does not make
  listening the preferred response to every stressful day.
- [ ] **TG11 · Versions of a creation.** Let Aiko follow an abandoned draft,
  a branch and a revision she returns to. Use actual artifact or revision
  references. A name match cannot make two independent drawings versions
  of one another. Keep her current taste separate from historical choices.
- [ ] **TG12 · Shared language.** Connect the first suggestion, adoption,
  uses and a later redefinition of a private expression. Replay both who
  suggested the term and what it means now. Keep the existing shorthand
  validator authoritative.
- [ ] **TG13 · Encounter with a work.** Connect a catalogue discovery,
  seeing an image, discussing a description and Aiko's own interpretation.
  Keep access per person, medium and edition. A shared title cannot let
  Aiko claim she heard a recording, read a book or saw a later episode.

## TG1 replay findings

[Paired replay](../../scripts/typed_memory_replay.py) fixes the strong hit,
primary assignment and one available sibling slot. It uses real memory
admission, local Qwen 0.6B embeddings, RAG expansion and formatting and a
short fictional reply prompt. Run with `python -m scripts.typed_memory_replay
--model tranhuythang9999/deepseek-v4-pro-9b-heretic:q6k --seed 71`.
Identical packets share a generation. Set `TG_MODE=extract` for the
collector arm, which seeds the original and lets the ordinary worker
interpret the later exchange without a supplied link.

In eight deliberately split histories the current expansion missed all
eight companions by construction. The reviewed pairs let Aiko name the
rescheduled day, cancellation, attempt, intended recipient, corrected
location, different context, changed preference and exception. The replies
occasionally blurred planned and actual recipients or added speculation.
The same-topic control kept both notes but hedged a reported completion.
An unrelated lamp was correctly left out. This measures the opportunity
given a particular hit, not the prevalence of split histories or normal
chat quality.

All ten collector calls completed and wrote an update. None proposed a
link in the nine positive cases. One unrelated completion combined the
old and new objects in the text. Capture is a prerequisite. Evaluate
this separately before attributing improvements to retrieval.

## TG2 direct links

The [read-only view](../../app/core/memory/typed_groups.py) separates revisions
from contextual contrasts. One observation can play different roles in both.
Plan reports remain a third kind. Only a source-checked, directly linked
pair qualifies. The same ten controlled histories matched the reviewed
selection in both the eight split cases and the two controls. The direct and
reviewed packets shared generation when identical. No new membership table.
66 focused tests, including both indexed lookup directions, visibility,
withdrawal and multiple kinds, passed. The affected selection passed 31.

**Open capture problem.** A replay-only prompt emphasizing nested links
yielded five correct links out of nine opportunities, but also duplicate
notes. The unrelated object acquired the earlier plan's outcome in prose
even though validation rejected the link. Moving the instruction earlier
within the proposed note fared worse. Neither prompt ships.

- [ ] **TG2a · Capture without blending.** Test a separate choice of an
  offered identity within the same extraction call. Validate the new
  note on its own first. Include competing plans, different objects with
  multiple shared words, and no matching plan. A rejected link must
  leave no invented outcome in prose. Require independent examples
  before enabling a new writer. Report coverage separately from TG3.

The [compact choice trial](../../scripts/group_capture_replay.py) adds
a structured list of links alongside the ordinary notes in one local
collector call. It pairs a link only to a single exact whole-message citation
and lets ordinary admission decide. The format is confined to replay.
The ten histories above and seven additional histories include two similar
objects, a different actor, a denial and a competing plan.

The initial trial accepted the wrong actor and completed a mural from
finishing a tray with the same modifiers. Six targeted regressions failed.
Plan reports now recheck the first-person action and simple named targets
on admission and read. This can withhold indirect English reports. The
checks do not identify every paraphrase or fix unsupported free text.
There is no rewrite of earlier notes.

With the same local model at seeds 71 and 127 all 34 calls completed.
The view recovered 5/13 and 6/13 expected links respectively. None of the
four negative cases in either run gained an unsupported link. Only nine
and eight of the 17 exchanges respectively produced a stored note, including
unlinked observations. These failures rule out enabling the format. Next
measure which stage loses the independent observation before adjusting
link selection. Include heard speech, multiple actors and incomplete targets.

## TG3 completed-turn comparison

The [comparison](../../app/core/conversation/group_shadow.py) runs after
the reply on eligible turns of the concept pilot with long-term memory on.
The [review tool](../../scripts/review_concept_shadow.py) counts additions,
replacements, ineligible anchors, missing links and incomplete views.
It reports the candidate and any displaced sibling without repeating memory
text in the new fields. No additional inference, embedding or exposure.

With one spare sibling slot and 400 spare tokens, all eight split cases
would add the intended note. The other two cases stayed unchanged. At seed
127 the measured prompt increase for the eight pairs was 54–180 tokens.
The slowest of the ten comparisons was under 1 ms in tiny isolated stores.
This is not a production latency estimate. 47 focused and 169 representative
affected tests passed, including disabled/preview paths, an unchanged
assembled prompt, protected pins and direct hits, and unchanged exposure.

**Open observation.** Review the proportion of eligible comparisons and
missed links in ordinary use. Check actual relevance, any displaced detail
and the tail of the latency distribution before considering activation.

## TG2a · Trace missing observations

Fictional local DeepSeek Q6K, seed 71, 17 histories per arm. Each history
had an earlier cited note and one new report. Every call finished and
advanced its watermark. The ordinary collector wrote 16 notes and formed
zero of 13 intended links. In two negative controls it credited completion
to the earlier object despite a different object in the new quote. The
compact arm wrote nine notes. Four calls proposed links without any note,
two notes failed admission (invalid basis and denial of completion), and
two accepted observations disappeared on a refused contextual relation.

After preserving the short literal update and allowing exact attributed
denials, the same run saved 17 and 12 respectively. Both object swaps were
gone. Link coverage held at zero and five respectively. Missing proposals
and the invalid basis still abstained. The experimental format stays off.
Run [group capture](../../scripts/group_capture_replay.py) with
`TG_MODE=ordinary` or `compact` for the stage trace.

## TG2a and TG3 · From ordinary collector to shadow comparison

The collector now tests a unique offered target for a short literal report.
It uses existing optional links and admission, with no change to the model
request. The [matcher](../../app/core/memory/linked_updates.py) is limited to
explicit English constructions. Repeated or competing matches abstain.
The compact format remains off. The scope of TG2a stays open for broader
language and for verification against ordinary use.

One first-pass negative preserved the absence of a link but turned “it”
into a named project in prose. The possible old project was visible in the
recent notes even when the intention shortlist was empty. Both paths now
protect this report. A separate control found the word “complete” inside
a literal intention could trigger the completion guard.

Local DeepSeek Q6K and Qwen3 embeddings, seeds 71 and 127. Each run used
28 separate fictional histories. Earlier notes were seeded from cited
reports. All 28 later notes were produced by the ordinary collector in one
call each. Per run:

| Check | Result |
| --- | --- |
| Original positives | 11 of 13 linked, up from zero at seed 71 |
| Additional positives | 5 of 5 linked |
| Negative controls | 0 of 10 linked. All kept the actual words |
| Shadow at one strong anchor, one slot and 400 spare tokens | 15 would add the intended counterpart, one pair already visible, 12 with no link |

The held-out inputs are now regression cases. Reordered ferry wording and
a change of verb from sewing to finishing curtains remained unlinked. Both
observations survived. The probe fixes the anchor and topic split, reuses
the first report as the query where a fixture has no question and only
measures the next selection. It does not measure natural top-k, actual
answers or the value of enabling expansion. No live retrieval change.

## TG4 · Two reports, how many occasions?

[Delayed occasion replay](../../scripts/group_occasion_replay.py) seeds
two admitted reports 30 days apart in separate persisted topic clusters.
It fixes their IDs and assignments, then reloads the sources for review.
This tests identity after retrieval. The live frequency route still has
its existing recent-message window. No inference or group writes were
added to a live turn.

Local DeepSeek Q6K at seeds 71 and 127 gave the same results. All 48
judgments completed across the three review formats and eight histories.
The existing narrow language check on these source pairs handled both
retellings, both explicit repeats and all four unresolved cases. Identical
reports, possible recurrence, a different object and a second replacement
part did not establish a count. Two reports always remained two reports.

| Review | Raw correct out of 8 | Supported counts out of 4 | Wrong counts after source checks |
| --- | ---: | ---: | ---: |
| Original structured output | 2 | 2 | 0 |
| Explicit field guidance | 4 | 3 | 0 |
| Same guidance with open string label | 4 | 3 | 0 |

The original model proposed “same” for every pair. Field guidance recovered
the second stall and an ambiguous duplicate. Removing the label enum made
no further difference. The repeated printer jam still went unresolved after
citation checks. Keep model review experimental.

Editing or deleting either source invalidated every prior count in the
regressions. A topic merge, repeated source, reversed order and a different
account could not reuse it either. Tests also checked zero exposure credit
and a read-only comparison. Future work should test naturally retrieved
pairs and three or more reports before extending the window.

## TG6 · Retrospectives on named projects

[Project replay](../../scripts/project_group_replay.py), local DeepSeek Q6K,
seed 71, through the existing project-purpose route. The initial 13 fictional
histories supplied exactly the expected original remarks in 2 cases. The
greenhouse map inherited the garden map's result. Jo's copy of a guide
counted as ours. A shared noun also joined a cover and an unrelated plan.

The revised route selected the expected original remarks in 13/13 plus
4/4 additional histories. Two direct responses and 15 completed model
answers. The garden gate result stayed with the garden. Copying dots to the
greenhouse established no use. Reports under a new name answered questions
about both names. A conflicting title prompted clarification. A separate
goal about tools stayed open. Deleting or editing the rename withdrew the
connection. Giving or lending something left the intended use open.

The replay measures this answer path in isolation, without other prompt
providers. Selection doesn't guarantee exact wording. One reply assumed a
loan meant the manual remained in the riders' hands. A report that someone
used an item to find something can also turn into a claim that they found
it. Keep those distinctions for follow-up. The title check is deliberately
narrow and can miss indirect references or more than one rename.

## TG5 · Keep deriving membership from evidence

[Lifecycle checks](../../tests/test_group_lifecycle.py) exercised both
indexed link types across a SQLite reopen, persistent TopicGraph rebuild,
label change, pin and unpin. Replacing persisted assignments to simulate
a split and merge kept both lookup directions intact. A different owner
could not see the group and deleting its root removed the link. Existing
typed-group tests cover edited sources and withdrawn reports.

On 128 synthetic rows with fixed two-dimensional vectors the two existing
reverse indexes occupied 8 KiB combined both before and after the inserts,
measured by pages freed on a disposable in-memory backup. Updating the
fixture (message, admission, link and store write) took 37.7 ms at p95 and
one group lookup took 0.20 ms at p95 over 128 reads. No extra persistent
index or membership update was required, and reads made zero SQLite writes.
These small-store timings exclude model and embedding time. Reconsider
materialization only for a group with a measured gap in this approach.

## TG8 · Optional associations and requested history

[Local paired replay](../../scripts/group_association_replay.py), DeepSeek
Q6K at seed 71. Each of 14 turns had its own fresh fictional history. L56's
admitted action and outcome packets came from a fixed candidate five days
earlier. We compared the turn alone, offering the memory, checking the
current requirements before offering it, general guidance and guidance
specific to the task. Repeated inputs reuse a reply within one case. There
were 48 separate generations for 70 comparisons. The prerequisites and
whether recall was requested were reviewed in advance. This tests how a
candidate affects the answer, not automatic selection or intent detection.

On three applicable transfers the scoped arm used the available spare
or duplicate. The photo-editing example prompted a natural comparison to
trying a different harmony on a duplicate score. Both physical trials
already suggested a spare without that example. Four turns about a race,
a solo, an exhibition and dance finals stayed on the current story with
review. Offering the old example unconditionally connected wood finish to
the exhibition and even implied finding a spreadsheet column contributed
to the dance result.

Three questions explicitly requested history. All three kept their sources
even when repeating that approach now was impossible. Unqualified evidence
made the model claim two of Mira's actions as its own. Identifying the
speaker and limiting the task to recollection gave three correctly
attributed answers without present-day instructions.

Withholding a source alone did not prevent proposing a test on the
protected scarf. Softer language about limits still produced workarounds
in three blocked trials. With the actual limiting clause and an explanation
of the missing requirement, none of those three replies proposed the
forbidden action. One still treated extracting data as a prerequisite to
any change of harmony. The uncertain-resource case assumed small changes
were safe. Keep this offline. Test unfamiliar constraints, more natural
wording and recognition of current resources without reviewer labels before
considering any change to live associations.

## TG7 · Learning from contrasts

**Replay complete. Keep it offline.** The [comparison](../../scripts/group_contrast_replay.py)
runs the existing user communication-style proposer and storage path twice
in each fresh store, nine days apart. Each pair gets the same messages,
admitted preferences, embeddings and two-note budget. One pending note
stays fixed. The other slot either keeps the usual high-salience note or
takes a single earlier account from a verified contrast or revision. For
repeated reports without a link, a unique matching activity can supply that
account. An ambiguous match, a second filing of the same message or an
incomplete view leaves the original selection intact. No group is evidence.

With local DeepSeek V4 Pro 9B Heretic Q6K, Qwen3 embeddings, thinking off,
seed 71 and an 8192 output ceiling, all 92 calls across the following
comparisons finished. These are isolated proposer runs with seeded notes.
They measure stored candidates, source lineage and dependency review.
They do not measure promotion, natural recall or the resulting chat reply.

| Inputs and proposer | Histories per selection policy | Result after the update |
| --- | ---: | --- |
| Ordinary eligible notes, current proposer | 5 | The related account helped store the reversal. Neither selection added independent support for the repeat or kept the exception. |
| Attributed notes, same proposer with the replay source check | 5 plus 4 fresh | The reversal advantage flipped on the original cases. Neither selection stored the new preference on the fresh reversal. One initial pair produced no stored concepts despite completed output. |
| Attributed notes, [literal choice trial](../../scripts/contrast_choices.py) | 5 plus 4 fresh | Both selections preserved both independent repeats, both exclusions, both replacements, the duplicate and both pairs of separate contexts. |

The collector's attribution can look like quoted speech to the style worker.
A regression reproduces that rejection on an actual extractor write. The
replay adapter accepts only the exact attributed form of one complete
first-person report with a matching speaker and receipt revision. Other
people's words, edits and fragments remain excluded. The normal worker
still uses its original rule. Qualifier parsing now uses that same predicate.

Simply offering the related report did not reliably help. In one run the
proposer added a dry tone to a request for short answers. It also tried to
infer a desire for lengthy replies from an exception. The literal trial let
the model select a report or pass and used the cited wording for a narrow
set of English preferences. It ran the ordinary scope, persistence and
dependency checks. Update inputs ranged from 1046 to 1226 tokens versus
1954 to 2372 for the regular proposer on the same attributed histories.

**Reconsideration.** The two independent reports yielded two valid sources
and editing the second left one. Two filings of one message yielded one
source and editing that message left zero. A linked reversal invalidated
the old basis before synthesis. After editing the replacement, its basis
was invalid and the original retained its superseded flag. No assertion
that the user had reverted was warranted. Separate activities kept
independent support.

**Open follow-up.** Saving a narrower exception left an older general rule
matching in both exception probes. The replay's read-only check recognized
a current, directly linked exception to the same style and activity in both
probes. It withdrew the block when the evidence disappeared. Test ordinary
extraction, overlapping exceptions, natural activity wording, and mixed
batches before changing live learning or selection. Do not treat a matching
activity alone as evidence that two requests agree.

Run `python -m scripts.group_contrast_replay --model <local-model> --seed 71`.
Set `TG7_ORIGINAL=1` for ordinary unwrapped reports. Otherwise the replay
tests attributed notes. Set `TG7_LITERAL=1` for the additional choice trial
or `TG7_FRESH=1` for the four further histories. Each run compares both
selection policies.

### TG7 follow-up · Recognizing a personal report

The ordinary worker now checks the collector's attribution against the
whole user message. The short-request path also handles simple first-person
communication preferences. The optional group selection and the earlier
literal-choice trial remain replay switches. The attribution adapter has
been removed from the replay so the default exercises the live predicate.

With the same local setup and seed, all 18 original and fresh histories
stored the initial report verbatim. Both replacements succeeded under both
selection policies. Only ordinary selection credited the second independent
report in both repeat histories. The optional related-note swap remains
off. Both exception cases still needed separate work.

With `TG7_ATTRIBUTION=1`, four additional histories per policy tested a
fronted activity, another person's quotation, a supposition and a mixed
batch. All 16 worker calls completed. Both policies kept the direct reports
and withheld the quoted and hypothetical updates from the proposer.
The mixed batch preserved the short reports and also stored the separate
free-form preference. A separate extractor regression exercises both
attribution formats, ownership and later source edits. These tests cover
candidate learning with seeded inputs, without claiming ordinary-use rates.

### TG7 follow-up · Keeping a preference and its exceptions

With `TG7_EXCEPTIONS=1` the [worker replay](../../scripts/group_contrast_replay.py)
compared the two existing selection policies on three histories using the
same local model, embeddings and seed. All 12 worker calls completed.
In all six updates the model asked to replace the earlier concept even
with the exception guidance. The writer kept the selected report, ignored
the replacement instruction and preserved the original. Each stored pair
had an intact general preference and a separately cited exception. The
older experimental `blocked` field covers only its original narrow grammar.

Run `python -m scripts.tg7_exception_replay --model <local-model> --seed 71`
for the [chat selection check](../../scripts/tg7_exception_replay.py).
It seeds active lines from verified fictional reports and runs ordinary
concept selection with memory search disabled. All 15 selections matched
the expected counts. In troubleshooting, code review and rehearsals the
original appeared before qualification, stayed out of the exception both
before and after activating the narrower guide, appeared once outside the
exception and returned when the update was withdrawn.

The short reply probe used the selected region and a minimal fictional
persona. A first pass turned a preference for pointed questions into advice
for keeping tempo. Framing delivery as optional and keeping the message
first removed that claim in the final 15 replies. The rehearsal answer
discussed tempo directly without necessarily asking a question. This checks
availability and a sample of replies, not the full running session or
natural extraction rates. Tests also cover overlapping exceptions, source
deletion, distinct activities and actions, and a one-time outcome.

Limits remain. A short report needs a recognizable action, activity and
explicit exclusion. Unlinked qualifications require both guides to reach
selection together. Keep broader paraphrases and the frequency of missing
links under observation before expanding the match.

## TG2a follow-up · A shorter report about an earlier plan

Run the [ordinary collector replay](../../scripts/group_capture_replay.py)
with `TG_MODE=ordinary`, `TG_NATURAL=1` and seed 71. With local DeepSeek
Q6K and Qwen3 embeddings, the baseline missed four links and kept five
controls separate. After allowing a transport modifier to move and the
named work to stand for a making plan, six of six linked, including two
new histories. None of the five controls linked. The original 28 histories
gave 18 intended links and ten correct abstentions. Each later observation
was collected in one completed call. The earlier plans were seeded.
A known recipient on a plan supplies context only. Completion need not
mean delivery. TG2a remains open for ordinary-use coverage.

## TG14 · Knowing someone without assuming

The [personal expectation replay](../../scripts/personal_expectation_replay.py)
runs the ordinary turn with synthetic history, without and with a seeded
tentative user concept. Use the same local setup as TG7, then repeat with
`TG14_FRESH=1`. Seed 71, 12 original and six additional histories, two
arms each. The replay supplies the rendered hypothesis region. The selector
itself is checked separately in a regression test.

The baseline mistook a cancelled bus for a preference for solitude, read
a quick decision into a one-word response and asked what the user wanted
to achieve when asked to recall an instruction. General prompt changes and
an experimental model reading still confused speakers or invented motives.
The final checks cover three related items.

- TG14. In the nine histories about preferences, Aiko could suggest a quiet
  evening and welcome a different choice. The transport constraints left
  comparative taste open. A related tentative reading yielded to both
  explicit distinctions. The replay tests use of an existing hunch. They
  do not establish how frequently one forms or changes over months.
- CN37. In five histories, choices constrained by Aiko's own questions
  remained weak evidence, open questions supported a description of the
  brief answers and an explicit preference for longer conversation stood.
- CN38. In four histories a thank-you stayed local. Both concrete requests
  retained their conditions. These answers preserve the user's own words,
  including references such as “do that”, rather than reconstructing an
  implied standing rule.

Both arms completed all 18 turns. Twelve per arm used a bounded practical
answer, six generated replies. The distinction between appreciation and
instruction is limited to a clear recent exchange. Check older, ambiguous
or competing accounts separately before widening this route.

## TG7a and TG7b · The request on this occasion

Run the exception replay with `TG7_DELIVERY=1` and the contrast replay with
`TG7_DURATION=1` on local DeepSeek Q6K, seed 71. Each of three conflicting
delivery preferences used to surface. All three now yield to the local
request and return on a fresh ordinary turn. The original 15 selections
also passed. In the small reply probe the brief answer was “4”. The
walkthrough opened with a request for context. Selection leaves wording
and whether to ask a question to the model.

Before filtering temporary reports, the ordinary worker made a standing
candidate from each of “this time” and “just for now”. Neither was offered
under either policy on replay. A clear reversal superseded its predecessor
under both. The ordinary route counted the two independent matching reports.
The experimental contrast selection still retained just one in that case.
Leave the experiment off. This is a bounded check of attributed reports,
not a measurement of how often the collector writes one in ordinary use.

## CN41 · A listening request and the next question

In [support role replay](../../scripts/support_role_replay.py) the first
workplace vent received task advice after a rhetorical question. A general
prompt reminder still produced invented details about a lost booking and
two volunteer assignments. Reusing the existing reply reader for a short
follow-up after a listening request kept all three reactions with the
speaker, with no plan or invented backstory. Two sounded very similar.
The signal only shapes the current reply. Its classifier can stay neutral.

Local DeepSeek Q6K, seed 71, completed 12 four-turn conversations across
three problems. Explicit planning, stopping and resuming still switched
modes, and the fresh vent four days later received listening in all 12.
The advice can be generic. A coverage gap remains for less direct phrasing
and questions that mix genuine requests with exasperation. The shared
checks passed 123 focused and 616 selected tests including the prompt
ladder and reply reader. No new prompt block or stored preference.

## TG9 and CN42 · What has actually been answered

[Question parts replay](../../scripts/question_parts_replay.py) used local
Qwen3 embeddings and a real disposable cue store. In 14 histories, six
initial settlements were wrong. Time expressions counted as venues or
another person's detail crossed a clause boundary. All 14 sets of used
seeds matched after the change. The three seeds for a single person had
distinct subject keys because the store supersedes a live duplicate key.
In this first pass a combined question stayed pending after a partial
answer and could not accumulate fragments across separate turns. See
the TG9 follow-up below for the later same-chat comparison.

With `TG9_LATER=1`, local DeepSeek Q6K at seed 71 ran the ordinary
collector and a new chat four days later. The initial six answers each
quoted both statements, even a different person's venue. A more focused
model read alone still picked one wrong venue. The final six answers
returned both corrected times, both matching venues, and two explicit
limits on what the retrieved messages showed. Source chat mattered. The
collector did not consistently save a separate event for every correction.

In [story replay](../../scripts/story_answer_replay.py) at the same seed,
all three unfinished explanations and all three pauses got a small sign
of attention. Three invitations got guesses. Three direct reveals got
reactions. None repeated the question. The reactions could be generic,
and this set does not establish reliability on real stories. Keep the
group pilot open until it adds something beyond the existing readers.

## TG10 and CN40 · The same method for different goals

The [partial suggestion replay](../../scripts/partial_suggestion_replay.py)
runs the ordinary collector, then reopens the store with a separate chat
four days later. With local DeepSeek Q6K, Qwen3 embeddings and seed 71 the
original eight cases kept both substitutions, both explicit effects and
both independent choices intact. The two open decisions did not imply use.

With `TG10_METHOD=1`, both projects received the same suggestion. The first
pass could not locate any of the twelve accounts. Requiring a literal
method and named goal in the adjacent report recovered ten. Accepting
an explicit, still-pending decision under the same checks brought the
total to 12 of 12. The negative results stayed with their projects and
a smooth outcome with a substitute was quoted without attributing cause.
This depended on the original messages. The extractor sometimes saved
no separate note. Competing accounts still block the shortcut.

All eight `episode_chat_replay --support-outcomes` checks passed, including
opposite results across settings and later requests to change roles.
The 79 focused checks include strategy scope, withdrawal and changed
constraints. Leave the proposed group experimental. This evidence supports
the existing readers, without granting credit for reuse or promoting a
helpful outcome to a standing preference.

## TG12 · A name can survive a change of meaning

[Shorthand replay](../../scripts/shorthand_change_replay.py) reopens a
fictional store after each collection pass. Run `TG12_ORIGIN` with
`assistant`, `user`, `unknown` and `literal`. The chat probe uses the
formatted pattern hits and a small fictional persona. Local DeepSeek
Q6K, Qwen3 embeddings, seed 71.

Both baseline histories credited Robin, even when Aiko proposed the name.
After the source check, each of four questions correctly paired the
speaker with the definition in force. A compact proposal had cited the
old definition alongside the actual correction. The fix uses the cited
correction alone when it independently states the proposed name and new
meaning. The normal validator still decides admission. Retirement and
literal furniture references stayed separate.

With only a redefinition, the initial collector omitted the meaning and
the reply invented both an origin and a meaning. Offering the compact
schema for an unqualified multiword label recovered a single definition.
The reply kept the origin open. A time clarification produced no shared
term, although the ordinary collector saved a paraphrase and the minimal
reply probe answered a vague time question too confidently. That probe
doesn't contain the ordinary chat history.

The existing reader can serve these explicit questions without a new
group. It does not track every later use. A second naming, a retirement,
an unavailable source or a different session can leave credit open.
Keep cross-session attribution and natural reuse under observation.


## TG9 follow-up · A question answered in pieces

Run `python -m scripts.question_parts_replay --seed 71` with local
Qwen3 embeddings (0.6b) and disposable cue stores. The expanded
single-turn replay initially missed 8 of 22 histories. It mistook
intervals for venues, accepted qualified or negated answers, and lost a
confirmed time beside an explicitly unknown venue. All 22 expected
sets of settled questions now match. This measures the seed matcher,
without a generative decision or any live chat data.


### Volunteered answers over time

`python -m scripts.curiosity_progress_replay --seed 71` reopens the
store on each turn. In 12 histories using local Qwen3 embeddings, both
orders settled, as did a corrected time and a later venue after unrelated
news. An explicit withdrawal, guesses, a different person's answer and
repeated answers to one part left the question open. A coat's fabric
and color combined, while the color of a rack stayed separate. The
managed checks also invalidated edits, deleted sources, owner and chat
changes. These are consumption receipts, not an answer index for chat.


### Offering the open part

`python -m scripts.curiosity_direction_replay --seed 71` checks the
ordinary provider and the wants path, then probes a minimal fictional
persona on local baytout3/qwen3.5-uncensored:9b. Both routes showed only
the open direction in each of two invitation cases. Neither showed the
seed for the remaining answer or the unrelated prize news. No preview
changed the row. The model followed the prize news. It did not repeat
answered details or use either invitation verbatim. It speculated about
a song and prior performances without supporting detail. Keep that
conversational grounding issue separate from the seed selection result.


### After she asks

`python -m scripts.curiosity_followup_replay --seed 71` ran 13 fresh
histories with the local embedding model, real seed settlement and
simulated delivery receipts. Five settled, including a rephrased time
question, a played venue question and a fully named answer. Eight
expired after one ask, including uncertain or competing replies, a
withdrawn earlier detail and missing delivery evidence. A separate test
covered an immediate spontaneous question after the first answer.
The broader selection passed 467 tests and 121 subtests. The final
focused run passed 65 tests. Keep TG9 open for broader question forms
and evidence of value beyond the existing chat readers. Nothing here
enables grouped recall in live prompts.


### Checking what a question assumes

Run `python -m scripts.curiosity_premise_replay --seed 71` with
`PREMISE_TRIAL=seeds` for the worker. Three fictional reports pair
a broad event with one extra fact. Only the local Qwen 3.5 9B and
Qwen3 embedding 0.6B ran, in disposable stores. Before the change
one draft resolved Saturday to November 28 and another put the
reporter in charge of preparing a recording. An intermediate run
even supplied the old weekday of a rescheduled event.

The final run saved four questions in six histories at seed 71 and
three in six at seed 89. None supplied an extra weekday or calendar
date or assigned the reporter a task. The controls include a question
about the choreography of a stated tap solo. Some drafts still took
things for granted, including pastries at a bakery opening or an
interview already having happened. A real quote anchors the topic
only. Keep the more general premise check open. Worker, subject and
connection tests passed (55 tests and three subtests).


### The spoken question

`PREMISE_TRIAL=chat` and `PREMISE_TRIAL=compact` run a controlled
venue question through the ordinary prompt assembler and TurnRunner
with a fictional persona, the shipped handling notes and a test cue
provider. The seed is supplied and the speaker invites curiosity.
This tests wording, not spontaneous timing or worker selection.

The worker's private rationale no longer rides with a quoted question
on either the cue or want path. It stays available for inspection.
At seed 71, local Qwen 3.5 9B and DeepSeek V4 Pro 9B Q6K each ran
six fictional histories at both 5,000 and 450 handling characters.
All 24 included the cue with the expected handling. DeepSeek asked
what kind of opening it was in the short version, and used the tap
solo when supplied. Qwen still suggested singing or acting for a
bare audition, sometimes included the speaker in preparations,
and once suggested a clock time for an interview with only a weekday.
DeepSeek also assumed a prior recording. Keep conversational wording
open. These trials establish cleaner inputs, not reliable restraint
in the generated answer.


### When Aiko's own question introduces a guess

`PREMISE_TRIAL=collector` puts a speculative question in fictional
history, then runs the user's answer through TurnRunner and the ordinary
collector with the inline notebook off. It records proposals and decisions
and checks the saved rows again after reopening each temporary store.
In the first six Qwen histories the collector put Mira at a bakery opening
based only on two correct citations about the event. Further controls
showed an invented friendship and a performer's action assigned to an
attendee.

At seed 71, local Qwen 3.5 9B and DeepSeek V4 Pro 9B Q6K each ran
nine histories with three events and three answers per event. None of
the 12 reports without attendance stored Mira as attending. All six
explicit attendance reports retained that role. The six replies without
a known subtype left singing, a job and a gallery unconfirmed in storage.
DeepSeek retained uncertainty about the job. Qwen once added "in person"
and in one short report kept only the bakery clarification without its
antecedent. Some replies themselves still elaborated on an unsupported
premise. These results address source roles and leave event timing,
self-contained wording and ordinary-use quality for further review.


### First-hand claims inside a private question

The local DeepSeek Q6K worker at seed 71 generated a claim of having
listened to someone else's radio interview. The only cited evidence was
the subject of the broadcast. The six raw worker outputs were identical
on replay. The admission check removed that draft and kept the other
two previously stored questions. Those still assumed pressure or a
ritual. Controls distinguish a named witness, an imagined visit and
a question about sound. The check covers common English first-person
forms and doesn't establish that a matching verb refers to the same event.

The affected-test selection reached 693 files through shared imports.
The focused integration run covered the collector, notebook, question
progress, cues, wants and delivery (682 tests and 121 subtests).
A final focused rerun including the cropped-quote control passed
145 tests and three subtests. Lint and backlog link checks passed.


### Testing the premise of an invited question

`scripts.curiosity_premise_replay` with `PREMISE_TRIAL=chat`,
`compact` and `fresh` at seed 71 used local DeepSeek V4 Pro 9B Q6K
and Qwen 3.5 9B, 8,192 context, 192 output tokens. Fresh trials
contrast an unspecified trial with a bicycle trial, and a launch
where only Aiko suggested a novel with one where Mira explicitly
named it. A switch to a kite is the control. Before the change the
ordinary reply guessed a guest list. A first structured attempt
quoted a trial correctly and still asked about a defendant.

Final run through TurnRunner with the controlled cue and synthetic
persona used one model call in each of 32 invitation turns. Both
models left acting, singing, a legal proceeding and a gallery open
in the bare cases. DeepSeek asked about the bicycle only when given.
Both pivots went through normal chat and followed the kite. This is
a targeted reading on an explicit subject match. The model may
pass, an incomplete reading can still fall back to chat, and it
doesn't make a cue appear. DeepSeek once assumed a radio interview
already happened. Qwen's short-budget reaction still imagined a
smell as present, and its kite response introduced a digital contrast.
Neither a real quote nor simpler wording guarantees fidelity.
Focused checks passed 245 tests and eight subtests.


### Withdrawing a detail without naming the field

The initial check reproduced four false settlements. A direct denial of
a previously supplied time or venue still let the next detail finish a
two-part question, both before and after a delivered ask. Settlement
now compares the denial against the verified source while it is in hand.

At seed 71, `scripts.curiosity_progress_replay` ran 21 histories
and `scripts.curiosity_followup_replay` ran 16 with real SQLite,
local Qwen3 embeddings (0.6B), controlled replies and simulated receipts.
All matched expectations. The earlier part reopened on the matching
denial. A different value, different person, question about a possible
change or explicit confirmation of no change left it alone. A delivered
ask still expired after one try if incomplete. No free-form model answer
was graded here. The check is intentionally limited to short, explicit
restatements. Focused tests passed 165 tests and 17 subtests.


### A bare unknown after a speculative question

`PREMISE_TRIAL=response` runs normal turns without a cue. In six paired
histories per model, seed 71, local DeepSeek Q6K and Qwen 3.5 9B
initially inferred distress, a musical performance or a reading from
unsupported questions. A prompt-only version even interpreted uncertainty
as a soft refusal. The final acknowledgment reading omitted the preceding
question for the decision only. All six bare unknowns across both models
left the guess open in a single call. Qwen leaned on similar reassurance.
The six controls bypassed the reading, including two new stories and
explicit answers. DeepSeek still challenged a bicycle clarification with
a legal interpretation and offered to attend a reading. Those need
separate attention. Focused checks passed 250 tests and eight subtests.


### Replacing a guessed interpretation with an answer

Expanded `PREMISE_TRIAL=response` to ten histories. A third-person
clarification can replace an interpretation without debating it. A
substantive confirmation can also stand on its own. Local DeepSeek
V4 Pro 9B Q6K and Qwen 3.5 9B at seeds 71 and 89 ran the ten histories
each. The second seed checks repeatability on the same material.
The 20 supplied-detail turns included a bicycle test, reading a chapter,
portrait photography, a confirmed lead role and a poetry workshop.
No answer reinstated a courtroom, assumed acting for the photographer,
or turned the reading into Aiko's own plan. DeepSeek sometimes just
restated the fact. Qwen still inferred intensity and teaching ability.
On seed 89 an extra question about attending the workshop led to
a retry that put the pair there. Replaying after preserving the
model's complete two-sentence reaction used one call and dropped
that extra question.

Twelve bare unknowns kept the guess open. Occasional generic reassurance
and an offer to watch for updates remain. The eight explicit pivots or
requests stayed on the ordinary path. Qwen responded to a request
for a title with a question instead of proposing one. Keep these
ordinary conversational gaps open. No grouped recall, live data or
background inference was used.


The affected-test selector reached 326 files through the shared
assembler. The representative run covering assembly, decisions,
question balance, cues and delivery passed 902 tests and 131 subtests.
After the final wording and echo checks the focused rerun passed
259 tests and eight subtests. Lint and backlog links passed.


### Hearing a feeling without supplying one

`scripts.social_assumption_replay` pairs five fictional accounts with and
without a named reaction. DeepSeek V4 Pro 9B Q6K and Qwen 3.5 9B ran
seed 71 through the local turn runner with a short fictional persona,
isolated SQLite stores and no live conversations. These are development
cases. The baseline added lost control, pride or missing circumstances.
Asking the model to list emotions privately still produced guesses.
The listening path now gives it room to simply offer company. The
clarification path can meet an emotion when supplied. Neither treats
generated analysis as a source.

In the final 20 turns, each took one call and persisted the displayed
line. Both models let a quiet departure stand and acknowledged explicit
sadness and nerves. Neither assigned the speaker's excitement to the
worried recipient outright. DeepSeek sometimes gave a generic response
or blurred two feelings. Qwen linked disappointment to silence without
a stated cause and still inferred effort in one celebration. No claim
about frequency or generalization to ordinary conversations.


### Effort belongs to the account

Set `SOCIAL_TRIAL=effort` for six paired histories and `transfer` for
four more pairs in the same isolated runner. On seed 71, both local
models initially took three weekends as evidence of dedication. Qwen
also inferred talent from ten minutes and work from an unknown practice
duration. Asking for an alternative alone sometimes produced the same
inference twice. The reader now distinguishes an event from its duration
and compares direct praise with the reported worker.

In the 24 final effort turns neither model inferred dedication from the
weekends, skill from the ten minutes or hours of practice from the
recording. Qwen did credit explicitly reported hard work. It still
called ten minutes a sprint and inferred enthusiasm from participation.
DeepSeek sometimes just restated the account. Seed 89 added 16 turns
involving a changed rota, a quiet visit, a map and a fence. They started
as fresh cases. An unsupported feeling about completing the map led to
a refinement and rerun. Both models then left the map maker's feeling
open and acknowledged explicit relief about a change even during a vent.
All 40 turns used one generation each and stored the displayed reply.

Keep figurative pace judgments, generic reactions and imagined perception
under review. The bare fence update still drew an invented scene on
the ordinary path, and Qwen judged sturdiness without seeing it. These
are fictional replay findings, not measurements of ordinary use.
The representative affected checks passed 1,042 tests during the first
change and 396 during the second. They covered assembly, reading, delivery
and adjacent conversation paths. The shared imports reach hundreds of
test files, so the two selections overlap.
