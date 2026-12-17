# Longitudinal memory evidence

This implements the four follow-ups in [memory-topic-correctness.md](../backlog/reviews/memory-topic-correctness.md).
These records enrich the basis of an interpretation; they are not confidence votes.

For a fresh shared name or a reported strategy, the extractor can propose
message IDs with literal terms or spans. Ollama can constrain these fields in
the same call as ordinary memories. The worker expands them using the messages
in its packed transcript and checks adoption, speaker, goal, constraints and
reported outcome before writing. A naming agreement alone supplies no booking.

An explicit private definition can cite the same user message for both
the definition and its adoption. If the proposed definition points back
to an older meaning, the newer declaration has to supply the complete
term and meaning itself before the reader can repair that citation.

For an explicit question about who suggested a shared term, the shorthand
reader checks the original naming and adoption messages separately from
the current definition. It looks for one verified proposal in the same
session and scope. A definition on its own can tell Aiko the meaning
while leaving the origin open. A literal use of the same words does not
trigger a naming history.

Inline notes and ordinary extracted memories also check who supplied a nickname.
For an explicit naming claim, the writer looks for the label in the cited
speaker's naming or adoption statement. A plain inline tag can use the
speaker's latest turn. The stored wording keeps the speaker's own account,
including when they credit someone else or agree to use a suggestion.
When someone chooses to leave an item unnamed, their own words supply any
reason recorded with that choice. A comparison can be remembered on its own.

A short user report can contain an announcement alongside another detail.
When an ordinary extracted note cites the later update, the writer can retain
the speaker's words with their message receipt. A citation confined to a bare
announcement needs only that sentence. A reported action can keep its context,
including what “that” referred to. This keeps who participated, and when,
at the level of detail the speaker supplied.

For short accounts of resuming an activity, the collector can keep a concrete
step and a wish in the speaker's words. A wish supplies no motive for the step.
For a direct question about continuing a former activity, recall can check
the next six stored IDs for a separately admitted update from the very next
exchange in the same chat. Both receipts must still match. Recalling a
schedule preserves its wording and leaves the group's identity open.

On short factual checks the original reports also distinguish a retelling,
another instance, a stated pattern and a later change. A plan, its trigger
and its outcome are separate claims. A completed action can have an unknown
day. For supported weekday reports the writer keeps the literal day and
lets the existing evidence resolver anchor it in the past. A confirmed
outcome can have a different day from the plan. Readiness alone leaves
completion unknown.

The collector can highlight a group activity subject to a condition
or a separate dated group action among the new turns. A suggestion
remains tentative. The collector can pass and no action is scheduled.
The reminder uses the existing extraction call and adds nothing to
unrelated chat prompts.

For a short conditional plan with a named group, the collector can
keep the speaker's full words as a report. “My friends” leaves the
speaker's participation open. “My friends and I” includes the speaker.
Neither establishes that Aiko was involved. When a single matching
report is available for a joint visit check, Aiko can quote it and
leave agreement and attendance open. Short weekday updates about a
change of state can also keep their exact wording. A delivery arriving
on Thursday establishes the arrival alone. Using the contents would
need separate evidence.

After checking the original messages, the reader can answer simple
first-person reports directly in the listener's voice. Aiko can say
“You mailed the invitation on Friday.” A speaker who forgot the day
is different from a day missing in recall. Complicated changes of
speaker and ambiguous group membership keep the original wording.
An empty daily overview contributes no evidence and leaves verified
messages available. These checks use only evidence on the turn.

An organization can achieve something without identifying the individual
who did the work. An earlier need or entry can supply context for a later
result. When several people share a name, each description stays with the
event that supplied it. Two visible, equally matching accounts can lead to
a clarification. A separate actor correction keeps the other participant
roles open or attributed as originally stated. A named occasion can carry
its corrected or uncertain weekday along with what happened. Later factual
checks can lead with the corrected day when the correction identifies
the earlier day. A tentative date stays tentative even if the story is
certain. Both reports stay in order when the correction is unclear.
An uncertain weekday for a named occasion cannot by itself support
an additional booking or the next occurrence. A complete quoted
day correction in a past-event proposal can survive an unfamiliar
correction label. The original account supplies the wording.
When the user asks for both the day and the story, reply guidance
separates the event date from the message timestamp. An earlier mention
can help recover a partial answer. An empty or unavailable lookup leaves
what the person previously disclosed open.

The merge check compares cited explanations even when the collector calls
them facts. An added reason can coexist with the original. A correction can
change the answer without changing Aiko's own choice. Reports of avoidance,
routine familiarity and completing a step can be recalled separately from
anything the person actually said about their feelings. The meaning of an
occasion stays with the action and response described in that account.

When a question combines Aiko's own choice with a check on the user's
motivation, the model can make its choice independently. A verified
first-person restatement following “Yes” can confirm the action alone.
Neither a possible explanation in Aiko's question nor a feature of the
new options counts as the user's reason. Without a verified report or
relevant recent turn the reader can leave the reason unknown.

For two named places, a short description can help with a practical choice.
The existing choice pass selects an option by name or declines. It can
offer a short opening or lead with the name. A recent similar opening
can give way to the feature first. Only the matching description supplies
the detail, including any limit such as a covered entrance. Earlier
questions about the same options add no features. A recommendation
creates no standing preference.
Conflicting descriptions and more complex requests stay with ordinary
conversation. These paths add no scheduled work or additional model pass.

For short identifier lookups in a fresh conversation, the reply can
receive a reminder to match all the requested details in one visible
user memory. With a close but incomplete match it can use the requested
fallback. This narrow check covers letter and number codes separated by
a hyphen or slash. Other evidence, including earlier turns and tools,
keeps the usual reply path.

When long-term memory is off, both Settings → Memory and Diary offer Turn memory on. The switch saves the local preference. Restart Aiko to start extraction and embedding with the new setting. Find a setting in the drawer can jump to a memory subsection, a settings area, or a named control such as the search provider or microphone input.

## Topic evidence profiles

`topic_evidence_profile` is a bounded read model over current eligible topic members.
It separates note count, recorded observation groups, actor/source-role mix, unknown
lineage, questions, recording dates, observed event dates and planned dates. A group
is recorded source separation, not proof of independence, truth or recurrence.
Plans and Aiko's reflections do not supply observed event recurrence. Missing and
truncated inputs remain visible. Question resolution is explicitly not assessed
until a real resolution receipt exists.

Profiles are exposed in topic-graph snapshots and appended to the actual focus
packets in concept synthesis, including reconsideration. They are context, not
additional citeable evidence, and do not change promotion gates or confidence.
No model call or live-data rewrite is needed to compute them.

The dated synthesis packet gives each offered focus topic space for an example.
It favors current source-backed user reports, postpones repeated notes from the
same message, and includes valid linked intentions and outcomes together where
they fit. Topic recall and personal-topic expansion favor those reports among
nearby semantic matches. External research remains searchable on its own merits.
This evidence selection works within the existing topic assignments.

## Overlapping memory groups

The read-only [group view](../app/core/memory/typed_groups.py) follows
existing plan reports and contextual relations from either endpoint.
It distinguishes plans and their updates, revisions of a claim, and
contrasts such as exceptions or different contexts. A memory can belong to
more than one group. An exception leaves the original claim in context.

The collector can link a short completion report to a unique plan to
make the named object even if the report omits its intended recipient.
The link establishes reported completion. Delivery and the recipient's
reaction remain open. It also recognizes a transport modifier moving
before the same named journey. Another mode, a different object, a
purchase plan or competing recipient matches do not support that inference.
The original user words and existing admission checks still govern the link.

The view starts with an owner and memory ID. It uses existing SQLite
indexes and checks source quotes, message roles, revisions and eligibility.
Only one hop is returned. An update does not establish a link to every
other update on the same topic. The view limits each lookup to two groups
and eight candidate links. Unavailable evidence or overflow marks a
partial view. An empty view says nothing about whether an outcome occurred.
No new memory, cluster assignment or concept evidence is created.

Completed extractor windows add owner-scoped `links_*` counts to pattern
intake. These distinguish unavailable and budget-omitted targets, empty
windows, skipped or unconfirmed proposals, ambiguous literal matches,
admission refusals, changes during embedding and actual writes. Offers
count windows, outcomes count candidates or edges. They are diagnostic
totals since instrumentation began. A missing proposal alone is not a
missed opportunity. Pending writes carry their counts until completion.

For short cited plans, comparisons also understand contracted commitments,
first-person perfect tense, "managed to" and named results such as getting
a piece of work finished. Grammar normalization is comparison-only. The
link keeps the unmodified report. Finishing an application does not say it
was submitted, and a bare pronoun does not identify a target.

Shared experience groups can connect an earlier wish to a later action
addressed to that speaker, and an action to the other speaker's explicit
response naming the same object and action. The action is the anchor. An
individual response does not imply a wish, motive or lasting taste. The
read checks full first-person English receipts in a bounded window of 64
memory IDs either side, including across sessions for one owner. It checks
competitors around the response too. Ambiguous matches, bare pronouns,
unsupported speakers and loose paraphrases stay separate. Members carry
message time and subject separately from any event date on the memory.

A personal significance group pairs a specific action with a separate
later account by the same speaker. A stated reason must repeat the action
and object. A statement that the named object mattered to the speaker
has its own `meaning` role and does not explain the earlier decision.
A purpose leaves success open. Competing actions, another speaker's
interpretation, inferred notes and uncertain guesses do not qualify. The
original action may also be in a shared experience group. These are
read-time views, with no second evidence vote or new conversation cue.

On completed turns covered by the [concept selection pilot](concept-integration.md#reviewing-the-t3-concept-selection-pilot),
the same local diagnostic can evaluate one additional linked memory.
It starts with the highest scoring fully visible direct hit above the
expansion threshold. When that yields no complete linked view, it can
check one more qualifying direct hit. It reuses the query embedding.
A candidate needs room within
the estimated token and sibling limits or a weaker unpinned sibling it can
replace. Incomplete views abstain. No live prompt, ranking or usage counters
change. The comparison records IDs, roles, costs and outcomes in the existing
512-turn history. Version 2 compares how many linked neighbors ordinary
recall already included with the estimated change in coverage and token
cost for one alternative. An extra linked note need not improve a reply.
It measures opportunities after the reply, so changes
between assembly and review can affect eligibility.

Run `python -m scripts.review_concept_shadow --examples 0` for aggregate
counts under `memory_groups`. A missing link is different from a withheld
or incomplete view. Neither tells us whether an unlinked update exists.

## Topic graph maintenance

The idle rebuild worker measures how many new embedded memories still
await grouping since the last build. Edits to one waiting memory count
once. Deleting, superseding or placing it releases its slot. A scheduled
rebuild still considers older isolated memories as well.

Until a topic is named, the graph uses a member's first sentence. It
refreshes that title on an edit or removal and derives it again on
restart. Only assigned names persist as labels. A label worker checks
that the same members and displayed title still belong to the topic
before applying a draft, so a newer rename takes precedence.

Run `python -m scripts.review_topic_health --limit 20` to compare each
recent assignment with the topic center excluding that memory and its
nearest assigned neighbors. One source message gets at most one neighbor
vote. A different majority is a review signal only. Scores describe the
current snapshot, not historical placement decisions. The report is
read-only and runs outside conversation turns.

The same command reports installation-wide counts for eligible and assigned
memories, title review, usable digest inputs, current retry reasons, collector
links and recent shadow comparisons. Use `--db PATH` for another SQLite
snapshot and `--digest-minimum N` to match a customized worker minimum
(default 6). Only the placement sample uses `--limit`. The report reads
stored evidence, emits counts, IDs and scores, and makes no model calls.

`digest_coverage` separates every mapped digest into full, partial, unusable
or missing using the ordinary recall checks at the reported time. Inspect
`check_topics` for the affected IDs. `alternative_sources` counts topics
with enough eligible sources despite losing their representative.
`thin_after_filtering` means too little usable evidence for a new digest.
Retry counts apply to unchanged inputs. Collector totals accumulate across
windows while shadow counts cover only retained completed turns. Coverage
and estimated token changes use version 2 comparisons.

An automatic name with only generic words, or one supported by at
most one sampled account despite repeated terms elsewhere, can get
a second look within the label worker's usual batch. This English
word-overlap check needs four distinct accounts. Another weak title
leaves the old one in place. A completed review waits for a new
fingerprint. A user-pinned name bypasses review.

## Topic digest recall

The label and digest workers sample up to eight and sixteen memories respectively.
Digest selection first removes records past their explicit relevance deadline,
even when the most salient member has expired. Old history with no such
deadline stays eligible. Labels and topic membership retain archival history.
Topics below the usable minimum wait for the next interval without generation.
New drafts must pass recall for every claim both before and after embedding.
If a later edit invalidates just one claim in a saved digest, the remaining
supported claims can still be recalled.
An unreadable cached digest gets a repair opportunity in the normal
worker budget, even with unchanged inputs. A failed repair waits in
the ordinary retry queue. Pending rows survive until their turn.
Unchanged failures wait one, two, four and then eight worker intervals.
The count and a content-free reason survive restarts. A new input
fingerprint or a successful write resets that sequence. Sparse evidence
is counted separately from failed drafts.
They keep the representative first and rotate among subjects and contexts.
In crowded groups they give distinct accounts and wording a chance before
backfilling details. Matching copies from the same cited messages share a slot.
This only affects worker inputs. The underlying topic keeps every member.
The digest writer checks for an explicit correction even when several records
repeat the original account.

The digest starts with a representative memory. A related source can supply a reason,
outcome, exception or correction when the records support the connection. Each claim
cites the sources needed for its meaning. A single memory can stand on its own.
The writer can keep an event date or a duration. Recording ages such as “11 hours ago”
are filtered during storage and recall. A cached digest containing stale wording is
eligible for replacement within the worker's normal batch and retry limits.

An explicit cause or event sequence must be supported by the words of a cited
account. A record's age dates its recording. Two separate recording dates do
not establish what happened next. When a historical draft adds a bridge the
sources do not state, the worker can store the brief, independently cited
observations in their original wording. If those observations cannot stand alone,
the existing retry policy applies. When the writer just repeats a companion note
as its explanation, a shared topic word alone is insufficient to attach it to the
focus. The focus can still stand on its own. Recall checks older claims against the same
rule. Unsupported clauses drop out of recall and their digests become eligible
for refresh on an ordinary worker pass.

The same checks apply to common statements of agreement and decisions
to continue. A suggestion, a shared trial and a positive reaction can
stand on their own. The digest preserves the wording of a decision,
including the participants and any limits. A verbatim observation or
declaration that someone suggested or agreed to something can be kept
as history of that exchange. Sources marked as intentions or future
plans keep their own scope.

Run `python -m scripts.topic_group_replay --model MODEL --seed 71` with
an installed local worker model to check crowded topics, corrections and
the difference between a trial, a limited agreement and an ongoing one.

Run `python -m scripts.topic_digest_replay --seed 71` with the local worker model
installed to exercise these rules on fictional clusters. It checks the stored
citations, recalls the digest two weeks later, and checks reuse without another generation.
Add `--reverse-context` to change the order and IDs of the supporting and unrelated records.

Ordinary recall, cluster expansion and the recall tool use the stored clause
receipt from the canonical digest. Each displayed clause cites living memory
IDs with the revisions recorded at generation. Eligibility and quote receipts
are rechecked on those sources. An edit outside a clause's citations leaves its
support intact. A stale citation removes its clause, and an expired digest
validity window removes the whole digest from recall.

The recall context labels each complete clause by subject, scope, source domain
and cited memory IDs. These are derived summaries. Older digests without clause
and revision receipts remain in storage and are withheld from recall. Edited
digest wording also needs a matching receipt to be eligible. When a
cluster digest has no usable clause, expansion can spend its usual sibling
budget on source memories. Digest validation uses the memory mirror and existing
receipts and requires no new model call or migration.

When a mixed digest reaches the 1,200-character recall budget, a question about
the user's own visit or observation can give a supported personal-history clause
first claim on the space. A question about general guidance or a reference can
give that place to an externally sourced world-knowledge clause. Whole clauses
retain their citations. Neutral questions, questions explicitly asking for both
accounts, and ties keep the stored order.

Each cited public finding must also pass the knowledge reader's validity,
edition and region checks for the question. These checks apply to ordinary
topic pages and to the raw siblings that can fill a digest's place. If only
personal notes survive a reference question, the digest marks the missing
external support. On a question about a specific reference, Aiko can leave the
answer there. She can also use a visit note to answer a separate personal
question or point to a way to check the source, such as a saved photo of the
requested page. Knowing where the photo is gives her no evidence of what it
says. If the person supplies the passage, she can quote it.

A numbered request needs evidence for the same edition or version.
Ordinal labels such as “second edition” match “edition 2”. An edition
year needs an edition label in the evidence or its version metadata.
Publication and retrieval dates alone do not qualify. A named beta or
stable channel must match too. For a direct manual question with only
public findings available, a selected phrase can identify one visible
note. The reply quotes the whole finding with its qualifications. A
missing or ambiguous match leaves the content unverified.

On these turns the existing reply call selects passages. A personal detail
must come from a visible, cited note and is attributed separately in the reply.
A separate personal question can still be answered if the requested
edition is missing. A lead needs an indication of access to the named
reference and must match the requested version. A mention of what the
visitor didn't learn from it supplies no such lead.
A separate retrieved document or public finding stays available to the ordinary
answer path. An explicit historical topic browse can still inspect older source records.

## Source-backed situations and outcomes

The ordinary extractor can attach optional `observation` receipts for a context,
action, explicit reported outcome and exceptions. Every field cites a literal
span from the memory's actual owner. Actions and outcomes use newly offered
turns. The packed earlier context can supply a qualification or exception when
the fresh evidence quotes an action or outcome about the same subject. The
extractor checks the link using shared topic words and requires the saved note
to retain the condition. A bare assent or a topic match alone supplies no new
action or outcome. Earlier facets carry `context_only` and stay separate from
the new evidence IDs and any claim about when the reported outcome occurred.
Quotes retain their source timestamp and role. Unknown facets remain absent; an empty object
does not manufacture context. Outcome quotes preserve their full clause,
including qualifications and negation; predicted benefits do not count.

Receipts are checked before and after embedding during queued writes and when
new concept evidence or topic-summary inputs are admitted. Source edits/deletion
invalidate them. Direct and topic recall recheck notes that carry earlier
qualifiers and show their verbatim facets while the sources are current. Literal
fallbacks keep any observation receipt that passes the same admission checks.
If an optional observation fails validation, the writer drops its facets and
checks the literal note again before saving it.
The original qualifiers remain in content and are also rendered in memory source
annotations. Differently scoped facets cannot collapse through cosine dedupe or
consolidation. The semantic revision includes these fields only when present,
so ordinary legacy hashes do not all change on upgrade. This adds no confidence
formula, model call, or compulsory extra memory.

## Reported follow-through

The extractor can link a new report to one of eight explicitly offered intentions.
It ranks intentions by overlap with new messages and nearby context from the
same actor, with recency as a tie-breaker. An independently supported memory
survives a refused or stale optional link. Optional follow-through preserves
the earlier intention.
The target is snapshotted before generation, removed from admission if its context
did not fit the prompt, and rechecked before persistence. The report must come
from the same actor, name the specific action and preserve its literal clause.
Known original message IDs must precede the report. Unknown original provenance
is marked as unknown rather than supplying an invented chronology.

States distinguish planned, reported action, reported completion, cancellation,
changed plan and explicitly unknown. Started/tried cannot become completion;
predictions, negated completion and an ambiguous "did it" cannot close a plan.
When admitting and rechecking an action or completion report, the worker
looks for first-person wording tied to the action. Reporting someone else's
success cannot complete the speaker's plan. For simple named targets it also
compares the object of completion with the planned object. These English
checks can miss indirect phrasing and paraphrases. A refused link leaves
the plan unsettled and the new observation eligible on its own merits.

For short, fully cited action reports alongside a possible plan, the collector
keeps the speaker's words so a similar older object cannot replace the one
they named. It also keeps qualifiers on simple preference updates. These
attributed notes still pass ordinary admission and source checks. Losing an
optional contextual link can leave the literal note intact, with no authority
to retire the earlier memory. An edit to the new testimony invalidates the note.

For these short observations, the ordinary collector can propose a missing
link using the two complete source messages. It considers only the earlier
IDs offered in this call, within one account. A named action needs a
compatible verb and the same specific object. A preference needs an explicit
correction, change, exception or two distinct contexts with comparable
descriptions of the same thing. More than one match leaves the link open.
The usual admission and revision checks still apply. The matcher cannot
generate a memory on a turn the model skipped. Its narrow English forms can
miss paraphrases and the offered set may omit a competing earlier memory.
The separate structured link format remains a replay experiment.

Original intentions are retained unchanged. The latest valid source-backed report
is a read model over indexed links; an edited report becomes unknown. These are
reports, not independent verification of execution or causal progress.

Topic profiles and source annotations expose those distinctions. Follow-up and
forward-curiosity production skip explicitly resolved old plans, and queued
forward questions cannot bypass that check even through a forced pool claim.
There is no extra model call, new proactive question or automatic promise
fulfilment based on elapsed time. Indexed reference lookup avoids rescanning the
whole memory table for every intention.

## Context changes and scoped concepts

Optional source-cited links distinguish corrections, explicitly changed
preferences, different contexts and counterexamples. Only a newly offered
message from the same actor can qualify a specific, snapshotted existing claim.
Both records are retained. A different situation or single contrasting episode
cannot supersede the original or turn into a universal opposite trait.

Current guidance loses support from resolved or elapsed intentions and from
expired, uncited legacy episodes. Historical narratives can still cite those
episodes. The live support check keeps independently supported alternatives
usable, and the existing lifecycle owns any status change. New linked reports
and corrections schedule a review of dependent concepts. Multiple valid
memory notes citing the same message count as one recorded support group in
the lifecycle assessment.

An explicit source review can withdraw a premise from one concept through
`DependencyLedger.withdraw_premise`. The original evidence and source history
remain inspectable. Any support set that needs the withdrawn premise becomes
ineligible. Synthesis cannot reinforce the same concept with that premise, and
duplicate consolidation carries the withdrawal into the survivor. An unrelated
concept can still use the source. No automatic semantic review is performed.

An explicit correction or reported preference change asks for review of the
linked basis. Existing dependent concepts stop being assertable on that basis;
the lifecycle worker still owns concept status. This does not mark the old
memory false, invalidate neighboring claims or automatically create a replacement.
Edited/deleted receipts and changed linked sources are treated conservatively
as unavailable support. Bounded, indexed lookups avoid full-table relation scans.

All personal concept proposers receive a bounded packet of dated sources,
including explicit contrasts and original claims. Source revisions are checked
again after generation. A conditional interpretation can retain literal,
source-cited contexts and exceptions through the existing applicability ledger,
beyond communication styles. Unsupported scope is rejected. Distinct scopes
cannot merge or reinforce through cosine similarity; surfacing checks current
scope and source validity, and frames an unknown context as a possible reading.

Topic dirtiness includes semantic source fingerprints, so new details can prompt
reconsideration even when topic labels and sizes stay the same. Ordinary legacy
support hashes remain stable; a new packet is not a new observation or confidence
vote. These changes add no model call and do not rewrite historical live data.

## Learned approaches in troubleshooting

An outcome-backed strategy is eligible when its goal and all constraints match
and its exceptions are absent. The newest matching report controls reuse of
the approach. A failure or a changed source withholds the approach within that
report's scope. A short follow-up can use the goal and constraints from a fresh,
active troubleshooting working set, including a chat-only task with no world
anchor. A suspended or conflicting working set supplies no inherited context.

## Recalling a particular episode

For supported retrospective questions, ordinary chat checks the retrieved
memories for a current, user-reported episode that matches the named subject.
A short follow-up can borrow the subject from recent conversation. The selected
evidence includes the action and latest reported result, including any remaining
problem. A verified correction replaces the earlier result. When several
episodes fit equally well, Aiko is prompted to ask one short question. She can
use a named subject to retrieve the episode on the next turn. Once the match is
verified, the reply model receives the identification and original question as
one request. A second clarification can carry the request forward while the
original question is in recent history. The transcript retains the original
messages.

Episode recall reuses the existing retrieval candidates and context budget.
An everyday question such as “Do you remember how it went with the air
purifier?” can retrieve the action and corrected result. “Did that do the
trick?” can use the preceding subject and carry the question through a
clarification. An explicit question about someone else's result stays on
the ordinary chat path for these phrasings.

For a first-check question about a new problem, the reply reader can use an
earlier experience quietly. It grounds its advice in words from the current
message and decides whether a specific clue or an invitation makes a
comparison worth saying aloud. A result from the earlier repair stays with
that repair.

Source checks exclude virtual, transient and other users' episodes. Restricted
wording, missing retrieval candidates and unavailable sources can limit recall.

## Requested look back

A question about what mattered or stood out across a week or month can draw on
dated user messages across that owner's remembered conversations. The lookup
counts separate chat dates mentioning a word and includes excerpts about shared
activities and personal significance. Repeated framing such as "I spent the
evening" carries little information. The cited activity word must occur as
a complete word in the excerpt. Counts describe conversations.
When the leading counts tie, the reply can show two different excerpts
and leave the time spent on each activity open.
Only the speaker can establish how much an experience meant to them. The scan
uses up to 1,500 recent messages in the requested window, or the last 30 days
for an unspecified recent period. The answer is assembled on request.

## When two descriptions share a name

A short update can refer to a name used with different descriptions in
recent messages. The reply can react to what the speaker says without
choosing a role from another story. A question repeating the event can
find the speaker's words over 180 days in the same owner's saved chats.
The same check can use a verified event quotation from a recalled note.
An omitted role stays open. This does not assume the descriptions identify
two separate people or create a directory of acquaintances.

## Tracing a shared idea

When the question names a feature and its project, a short proposal
can be matched to both, including a speaker's own account of an earlier
suggestion. An immediate reply using “it” can borrow the other speaker's
project within the same exchange. A later list of completed features
alone leaves credit open. Quoting the suggestion preserves the difference
between proposing something and making it.

A question naming two alternatives and asking for both favourites can
use a pair of adjacent, explicit first-person preferences. A later choice
for the evening needn't revise either one. Competing declarations and
a simple liking leave this shortcut unavailable.
A request for each person's view can recover two adjacent, explicit
first-person opinions on the same named subject. Quoting the exchange
leaves both present opinions open.
For a proposal followed by a question about trying or continuing it,
only the proposal supplies the activity to look up. A single adjacent
exchange can give the original offer, trial and both reactions. An
explicitly named trial and its two adjacent reactions can also follow
a unique direct proposal from an earlier chat. An intervening change
or a second proposal can make that link ambiguous.
Convenience for one week doesn't establish a mutual commitment.
When the user reports a trial and evaluates it, a note can keep those
two statements together. A stop request leaves the replacement open.
If only the user's two verified statements survive recall, Aiko can
describe the trial and response while leaving her earlier wishes and
the original suggestion unresolved.

An offer to repeat the activity can belong to that same conversation.
When the trial, activity and reply match, the history reader can quote
the offer and distinguish enjoyment, explicit acceptance and a limited
extension. A positive reaction alone leaves the decision open. Asking
about a new frequency or condition still needs its own evidence. A
counterproposal can be recalled as a suggestion even if the answer
to it is unavailable. These checks use the existing retrieval budget.

When asked for the day and story together, a single named event and
adjacent weekday check can recover the speaker's short answer. For a
source-cited event the collector can keep the topic and corrected or
tentative weekday together with the story. A separate comment about the
date mistake can stay in the source without becoming a general preference
or getting repeated in the answer.
This preserves a tentative day without treating the question as testimony.

Questions about how a shared activity started, who suggested an idea or who
tried it can retrieve the original, speaker-labelled exchange and later
reports of uptake. The lookup searches up to 1,500 recent messages over
180 days for the current owner. A short follow-up can use the activity named
in the preceding user turn. The answer can credit each contribution separately
and leave uptake open where the conversation only records a proposal.
For a direct “Who edited our …?” question about a named work the lookup
matches short, explicit statements of that role and work. A correction
to the writing credit leaves the editing credit intact. Conflicting
accounts can be quoted together. The original proposal can establish
who suggested the work without identifying who carried it out.

For a question about which part of a suggestion someone tried, the original
request can identify the subject of one adjacent proposal and report. The
answer can quote that report intact, preserving substitutions and the
speaker's own account of what helped. Multiple proposals, an unrelated
report or a competing account prevent this shortcut. When Aiko suggested
the same single method for two projects, the speaker's own report must
identify both method and project to use that match. A quoted decision
still in progress stays undecided. A smooth outcome after a substitution
doesn't establish what helped.

Someone can also volunteer what happened after a suggestion. On a short
report, the reader checks the last twelve turns for a single proposal with
at least two topic words in common. Wording such as “ended up” can extend
an empty lookup to the owner's last 30 days of original exchanges. Several
plausible proposals leave the reply on the ordinary chat path.

The reply reader uses the earlier action to interpret the news and checks
its quoted outcome against the new report. Aiko can acknowledge a cost she
overlooked when she offered the idea herself. The choice to mention her part
and the wording of the reaction stay with her.

## Choosing out of consideration

In an exchange about accommodating one another, a clear need to act
now can settle the choice without predicting whether another person
will wait or whether the action will succeed. A short statement of
possible extra time keeps that time uncertain. A reported agreement
can be repeated with its stated duration and Aiko's own earlier wish.
When both durations include units, she can check whether the activity
fits, just fits with no margin, or would run past the agreed wait.
This comparison makes no assumptions about travel or extra time.
If the activity has a duration and the agreement to wait has none, the
reply can ask whether the wait covers that duration. A tentative offer
stays tentative.
Conditional obligations, changed plans and additional requests stay
with conversational reasoning.

A personal wish and a considerate offer can share a sentence. When the
speaker then gives a remaining time and the duration of a proposed activity,
the reader can compare both quantities in seconds. A clear shortfall can
be stated alongside Aiko's own wish. Enough time leaves the choice open.
A later correction or conditional window goes back to conversational
judgment. The comparison makes no assumption about travel time.

When both speakers offer to accommodate each other, Aiko can separate her
own stated wish from her offer. This includes offers made because an
option might be easier for the other person. If they clarify what they want, she
can say what she would like too. A direct follow-up about her preference
can recover her own original words across a compromise. A practical need can settle the choice,
and “either's fine” leaves her free to pick. This uses the recent dialogue
already available to the turn. When the next question asks what each person
said, Aiko can quote their words even if some time has passed in the same
chat. A question naming a past occasion can also find the original exchange
in the speaker's remembered sessions from the past 180 days. If two visits
fit, Aiko can ask which one they meant. The exchange creates no standing preference.

## Applying a past taste to a fresh choice

For a purchase question, an offer or a free component alone cannot
rank final costs. A simple choice can prompt a question about both totals.
When price decides and comparable totals are stated, Aiko can compare
them directly, including a tie. A prior pair must connect to the named
options. Different currencies need a common basis. Other requirements can
settle a choice on their own. New chat messages retain currency signs
($, €, £, ¥) and percentages through input cleaning.

When the speaker asks how strongly a result supports an explanation, a
new detail about the same comparison can trigger a review. A condition
that differed between options might account for the difference. A shared
condition removes one possible explanation while leaving others open.
The reader checks explicit common conditions and a free versus paid pair
against the earlier report. Advice about which to buy remains a separate
decision.

For a simple "A had more or fewer X than B" report and a direct
evidence question, a checked reply can distinguish an exclusive feature,
one shared by both options and a feature reported on only one side. The
last can prompt a question about the other side. Broader comparisons
remain with the model.

A question naming both a work and a detail can ask who mentioned it and
how it changed Aiko's reading. The taste reader looks for the earliest
matching remark in the available 180 days and a distinct assistant reaction
that names both again. They can come from different sessions. Aiko quotes
what she found and leaves missing credit or a missing reaction open. The
first recorded mention only establishes who brought it up in those messages.

A question can also put "first" after the title or ask "what changed
for you?" A short report that somebody else spotted a detail can be
quoted as a report, keeping priority open. Aiko's own response still
needs separate evidence from the same work.

When asked which alternative she prefers, Aiko can retrieve her own relevant
remarks from remembered dialogue over the preceding 180 days. The current
reply receives the earlier reason and recent qualifications, including an
exception. The fresh choice is made in chat. An explicit question about how
her taste changed can use the same evidence.

## A shared routine after a change

An explicit question about what a switch would cost can recover a
favorite part of a routine from the speaker's own words. The reader
checks the person and the activity against the proposed change. Keeping
that time together leaves room for the benefit. Losing an occasion need
not mean losing the relationship. Ambiguous changes can invite a question.
An open invitation for Aiko's opinion still lets her choose what to mention.

A direct question about losing or keeping a named routine can retrieve the
earlier exchange and the speakers' later accounts. A remark describing a
change can lead to the new activity by name. The reply can distinguish a
shared purpose from a similar schedule, and the two speakers can miss
different things. Explicit reports of continuing or stopping can follow the
replacement by name. Silence about a part leaves its fate open.

## Choosing something to carry forward

An explicit invitation to pick a shared activity for the future can use
dated descriptions of time together and Aiko's own reasons for enjoying
it. Calendar windows constrain the search. A season name uses the speakers'
own references to that season and related activity. If only the user gave a
reason, Aiko can make a present-day choice. Both people can prefer different
things, and a pick by itself leaves plans open. When she has no recorded
reason or has reconsidered it, Aiko can explore what she'd try next
across up to three recent activities. A named option can focus the choice.
This uses the normal reply, without a separate planning pass.

## Changing parts in a shared activity

For puzzles and creative writing, Aiko can act on the part requested in the
current exchange or clarify a bare introduction. On an explicit question
about how her part changed, she can compare original user invitations from
remembered conversations over the past 180 days.

## Judging a past choice

A compact account of a preference, forecast or estimate and resulting
choice can support a direct check against the stated rule. An exception
can release a preference without specifying a replacement. A named fallback
can settle which option fit. Unclear estimates, mismatched choices and
revisions outside that account need contextual judgment.

When asked to judge an earlier decision, Aiko can look for original remarks
about what was expected, the choice itself and the reported result.
Time references supply context for a choice. They do not count as a second
choice. When only the subject of the decision is clear, the reply can ask
what was chosen. A later retelling of an expectation keeps its timing
qualified. The answer can use
the information available at the time or reconsider the choice with the
outcome known, depending on which question the user asked. Asking to judge
the choice with what was known at the time can prompt Aiko to ask what was
expected. An estimate supplied in the question itself also counts. When a
simple allocation matches the expected attendance, Aiko can explain the
one-per-person assumption and leave actual attendance and waste open. An
explicit requirement per attendee lets her compare the planned quantity to
the estimated need, including when one quantity was written in words.

## A new contribution to a shared story

When a creative request names one work and asks for the perspective at
an earlier choice, the story takes priority over evaluating that decision.
A single read supplies the matching brief and up to two explicitly reported
knowledge statements before a unique choice. Without that anchor the reader
requires explicit timing. Later discoveries and other works stay out. This
uses the existing reply, without a second opinion call.

For a separate conditional plan, one explicit availability report about a
named participant can qualify the selected branch. A conflict with that
assignment can leave a practical gap. It doesn't transfer responsibility or
establish completion. Ambiguous updates stay with conversational reasoning.

On a request to contribute to a named fictional work, Aiko can use earlier
creative wishes from both speakers. The reply receives up to three original
remarks per speaker, and an explicit change of mind can replace the speaker's
earlier direction. A proposed scene stays open for the user to accept or
change. A clear conflict about entry to a permanently closed place can prompt
a choice between the two conditions. If a meeting needs to happen inside an
empty place whose entrance must stay shut, Aiko can ask how the characters
get there. A route supplied by the speaker or characters already inside can
let her write the scene directly. When a later story wish blocks a route, or
a vent carries sound alone, Aiko can leave the characters' entry unresolved.

## A milestone in an ordinary update

A first-person update about a concrete action can recall the user's original
goal from remembered dialogue. The pilot checks the action, its subject and
expressed conditions such as doing it without notes. It handles the connection
in the current reply and leaves the practical news in focus.

For a short account of doing something without assistance, notes or a
pause, the existing reply reader can choose between the action and its
qualifying detail. Aiko can mention a matching personal goal or leave it
implicit. The report supplies the facts and who acted. Another person's
action stays with them and a partial performance keeps its limit. An
opening or movement can be a goal of its own. Performing just that portion
or using notes leaves a goal of performing the whole piece from memory
open for a later report. A separate opening or closing time can stand
on its own. More complex updates keep the ordinary conversation path.

## Choosing a visual detail

When asked what she would frame, Aiko can recover distinct observations of
her own from separate days. Their reasons must recur and have a counterpart
in the current description. Otherwise she can choose a detail on this occasion.

## Revisiting a project's purpose

A question about whether a named project did what the pair wanted can
recover the user's reason for starting it. For one explicit aim and a
single completion report, a pronoun immediately following the project
name can refer back to the finished work. Aiko can quote what the intended
person used it for. Sending something leaves arrival and use open. Someone
else's success or use of a different item leaves the original aim open.
Multiple reports and mixed purposes need the surrounding context.

The retrospective looks for the named item in the user's own reports.
A shared noun, another person's copy or the name of a component can
otherwise import an unrelated result. A single explicit rename after the
original aim lets a question under either title find later reports. The
route reads the declaration again each time and asks for clarification
when names collide. It does not create permanent aliases. Transfers, loans
and design changes can inform the answer while actual use stays open.

When the user asks whether a project served its purpose, the reply can draw
on their original account of why they began and their reports of what
happened. A named project in the preceding turn can resolve a short follow-up.
Learning a skill, finishing an artifact and making it useful to a recipient
can each have a different outcome. Wondering aloud whether the recipients
used the project leaves that outcome open.

## Validation

Paired checks cover missing/unknown provenance, shared observation roots,
source edits and deletion, queued writes, hypothetical and negated outcomes,
ambiguous completion, same-actor links, different contexts, explicit corrections,
scope-preserving dedupe and rendering, and source changes during generation.
SQLite round trips verify extractor admission, dependency review, queued cue
suppression and indexed link lookup. Representative affected checks cover the
memory-to-concept path; lint covers Python and frontend types. All test state is
isolated. These checks verify behavior, not the semantic quality of future model
output; review a fresh post-restart cohort before changing promotion thresholds.
