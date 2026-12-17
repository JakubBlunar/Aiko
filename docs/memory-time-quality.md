# Memory data quality and time

## Brain-chosen notes and important conversation details

The brain can write an invisible `[[remember:...]]` note during an ordinary reply,
without a tool pass or an extra inference call. Configuration-stable
`memory_awareness_block` instructions at the end of T0 explain what is worth
keeping: explicit requests, corrections, personal facts/projects, communication
needs, boundaries, agreed signals and Aiko's chosen recurring approaches. This
capability grammar supplies no conversational topic or stance offer and remains
available with a custom persona whenever the store and embedder are present.

The preferred source-backed form is:

```text
[[remember:{"content":"The user finds numbered steps helpful when setting things up.","quote":"Numbered steps help me when we set things up."}]]
[[remember:self:{"content":"I intend to use numbered setup steps.","quote":"I will use numbered setup steps.","temporal_type":"future_plan"}]]
```

User notes quote the user; self notes quote Aiko. The source window is the four
messages before the completed reply plus that reply itself, in the same session.
The host selects the source ID from a literal quotation rather than trusting a
model-supplied ID. The self example therefore requires those words in Aiko's saved
reply or an offered earlier reply. Unsupported/malformed structured notes are
refused; their JSON is never saved as a plain memory. Optional `temporal_type`
uses the existing catalogue; default is `durable`. Relative stored wording and
nested control tags are rejected in structured content. Source quotes retain the
original wording. Two distinct admitted notes may be attempted per reply.

Plain legacy user notes remain provisional; plain self tags still allow a new
personal declaration. A sourced paraphrase retains the conservative inferred,
scratchpad user-memory contract. A quotation proves its source identity, not
semantic entailment or a successful outcome. New receipts retain owner, message
revision and original time, and are rechecked after embedding. Existing memory
and concept consumers own recall, source validation and promotion; capture does
not force a concept or certify that a new practice has been carried out.

Ordinary recall labels uncited legacy user notes as unverified. A short
first-person preference can surface in the speaker's own words after a
source check, including the condition at the end. A collector proposal
about an explicitly single occasion can retain the complete account as
an event. Neither a similar notebook entry nor an isolated choice
establishes a broader preference.

If a paraphrase loses a condition, the collector and inline notebook can
keep the original clause with the speaker's display name. The name belongs
to the attribution. The quote, source ID and internal user role stay intact.

When the collector quotes an entire preference, the store can look for a
single matching provisional entry among the 32 most recent user notebook
notes. The original input must include that exact message in the same
session. The locked update checks the speaker, wording, timestamp and
revision before attaching a citation. This preserves the note's ID,
confidence, wording and tier. A different scope, an edited source or an
opposite preference cannot verify that note.

When a personal recall question also asks about frequency, the reply can
quote a single verified statement that explicitly describes recurrence,
including the circumstances. An isolated event leaves recurrence open.
This guidance also reaches replies after local recall or a conversation
lookup, without altering the saved user turn or the tool response.

Memory tags, including JSON with brackets or newlines, share one grammar across
capture, transcript/stream cleanup and vulnerability accounting. Self-disclosure
accounting sees the note's content rather than its supporting quote or JSON keys.
Incomplete, cancelled or blocked replies remain ineligible for memory learning.
Content-free `app.inline_memory` logs distinguish saved notes and refusal causes.

The ordinary extractor prioritizes useful interaction agreements alongside other
durable information. A user's communication need and Aiko's chosen response are
separate memories with separate owner citations. A preference need not qualify as
a formally adopted shared term or an outcome-backed learned strategy. Suggestions
and trials retain their qualifications. Rejected proposals do not consume the
per-run write allowance and hide later admitted memories.

A current, explicitly adopted name can also resolve a shorter reference such as
“the table” when the same clause mentions something in its agreed meaning. Two
matching names leave the short reference unresolved. A separate purpose such
as booking a table for dinner can give even the full name a literal reading.
This lookup uses the existing memory budget and creates no new memory.

For a proposed shared term citing one direct user declaration, extraction can
use that declaration as both definition and adoption in the session. Scope and
source checks still apply. Literal chores can suppress even a full name. A
direct meaning question about an explicitly retired name can recover its
retirement without offering the old definition for reuse.

## Planning windows

A possible experiment such as “I'd try going by bike” alone cannot support
a reported decision to do it. The source check distinguishes that suggestion
from an explicit intention such as “I'll try going by bike”.

For a short first-person plan, the full citation can supply timing even
when the collector paraphrases it in the present progressive. “Later” leaves
the day unspecified. In a retrospective reply, timing and outcome are
separate questions. A direct completion check can quote a verified matching
past action and object. Competing accounts remain for interpretation.

For short shared plans with a condition, the reply and collector use the
same distinction between an idea and an intention. Aiko can be interested
without promising to monitor the condition. A later question about whether
a plan was settled can also ask for a date. A reminder to check something
establishes neither a decision to go nor a time for the outing.

Elapsed plans keep `future_plan`: this denotes the source's intention, not a
prediction that the planned date is still ahead. Maintenance records a bounded
`plan_retirement` receipt with outcome unknown, preserves the original intended
date and grants the existing seven-day retrospective relevance window. Repeated
sweeps do not renew it. Historical plans remain available in archive but cannot
stock new forward questions or pass a queued forward-cue claim. Retrieval says
outcome unknown. Actual action/completion reports remain separate source-cited
records; elapsed time never supplies one. Promise status retains its own lifecycle.

Focused and representative affected checks cover expiry, clockless grace,
idempotence, rescheduling, retrieval, queued cues and concept synthesis. No live
memory was changed during implementation. Historical rows already converted to
past events need source review; their original modality cannot safely be guessed
from their current date/type alone.

## Promise extraction

An exact same-speaker commitment quote still establishes source identity, not
an invented deadline. A separate literal `deadline_quote` is resolved by the
server against that message's timestamp. Unstated, vague and unparseable times
stay unknown; date-only wording cannot acquire an exact clock. The quoted
timing and its precision remain in metadata. Immediate enactment and casual
reassurance are excluded by the extraction contract.
First-person wording alone is insufficient: a hope about present behavior or a
wish to pay attention does not establish an owned follow-up commitment. Timing
must be in the commitment's sentence or an adjacent stand-alone timing fragment;
a countdown for another event elsewhere in the message cannot date the promise.

A persisted source receipt and action comparison prevent an unchanged message
from becoming another commitment through paraphrasing, deadline changes or
terminal-status changes. A successful unchanged transcript window is skipped
before model generation. Failed writes/calls retain retry opportunity. New
messages and edited source windows are reconsidered, and explicit different
commitments or genuinely stated new deadlines remain possible. This changes
future writes, without deleting historical duplicates.
For a single uncoordinated action, the literal commitment quote also participates
in replay detection. Different generated action wording cannot mint another
obligation from the same quote. Quotes containing coordinated actions still need
the action comparison so distinct commitments remain possible.

## Claim wording and event-time precision

A report of using one option instead of another can support the action.
Where the cited words lack a statement of taste, substituting an item
alone cannot support a claim about what the speaker prefers.

When a name occurs with more than one description in the same session
window, a short eligible note can preserve the original report. An
unqualified name stays unqualified. If the proposed note joined several
such reports on the same name, the latest cited report can stand on its
own. The other messages do not become evidence for the event.

The ordinary extractor now distinguishes a reported paraphrase from a tentative
inference. Lexical backstops reject invented completion, unsupported frequency
and dropped situational conditions. Every batch candidate, including an inferred
one, requires a nonempty literal citation to an offered new turn from its owner.
Missing evidence produces a content-free `missing_evidence` refusal in the log;
it cannot bypass fidelity checks or retain a model-authored `event_time`. Such a
refusal is a lost candidate, not evidence of successful semantic abstention.
Inline provisional self notes retain their separate admission contract.

When a reply repeats just the action in Aiko's question, the hypothesis
judge leaves the proposed reason open. If a reported note imports that
reason from the question, source admission can keep the speaker's literal
account of the action. The question supplies context only. A reply giving
its own explanation still follows the ordinary evidence checks.

For a single direct request, both memory writers can retain the original
words when a condition comes after the action, as in “Please pause when
I raise my hand.” This keeps the person doing each part clear. Appreciation
of one response is separate from making such a request.

For an explicit principle in Aiko's own words, the extractor can correct
a misclassified proposal to a durable self note. The source must state
what she values or cares about. A stated tradeoff can stay with it.
An uncertain remark, a dictated line or a choice made in a hurry cannot
supply this evidence. The usual value proposer and lifecycle still decide
whether there is a recurring principle. Ordinary declarations of taste
without a stated principle stay out of the value proposer's individual
memory inputs. This leaves its thematic evidence available.

Aiko can also name a general quality she enjoys in a class of things.
An explicit preference for a texture across fabrics can recur even
when she mentions different settings. The quality remains part of the
claim. Liking that aspect alone doesn't reverse a broader dislike.
A reaction to a particular item still needs separate evidence.

When someone corrects Aiko, the extractor reads possessives from the speaker's
perspective and preserves who acted. A correction can establish whose object
was repaired without establishing that the speaker ever confused the owners.
For explicit claims that the named user mixed up ownership, admission checks
the cited user sentence for a first-person account of the mistake.

For short reports of a group's achievement, a proposal from either writer
can keep the full cited sentence. A possessive such as “my team” preserves
the connection without assigning individual credit. A direct “who” question
matching the action and details of a single verified report can use that
subject. Ordinary undated events remain distinct across occasions. An exact
repeat of one undated event with the same user citation can deduplicate
during insertion under the existing provenance and compatibility checks.

The collector compares fresh turns with up to 12 recent and 20 salient
notes. Up to four recent collector writes from the latest 32 rows get
priority even when older notes are pinned. If the full list would displace
new turns, it tries four short notes, then no comparisons. Only visible
references can be revision targets. The comparison skips archived notes,
other owners and outdated citations.

Both writers can preserve a short, fully cited report of a completed change
as one past event even if they proposed different time classes. Reversals
and distinct occasions keep their own receipts. A direct location correction
can replace a paraphrase only when the old source and note agree on the
subject and starting location.

For a concrete resemblance or a proposal that assigns credit for making an
object, the writers can store the speaker's cited words. The receipt keeps
who described, handled or made which object, including any uncertainty about
its maker. A short “I made it” can keep the preceding description from the
same message. The extractor records a neutral description as an event. An
explicit expression of taste can still become a preference. When a proposal
joins separate event confirmations, the receipt quotes them in source order.
These source-based replacements carry `source_note_fallback=artifact_account`
and go through the ordinary citation, length and stored-time checks.

On a later question about an object's description and maker, a short
artifact receipt can surface the complete original message after its revision
is checked. The turn reader selects the description and credit separately
from the speaker's words. It can also use original messages returned by
recall or conversation history. A credit must refer to the object and the
act in the question. If only handling was reported, Aiko can still give
the description and say that she doesn't remember the maker.

For both deliberate quoted notes and ordinary extraction, a paraphrase rejected
solely for dropping a condition can be replaced by an explicitly attributed,
literal source sentence. The rejected interpretation is discarded. The fallback
keeps the original whitespace, qualifications and owner and passes ordinary
admission again. It is bounded to four quotations of at most 1000 characters and
2000 characters of stored content. Relative wording cannot be copied into the
stored fallback. Proposed supersession, outcomes, relations and event times do
not carry over. Metadata marks `source_note_fallback=lost_condition`. Invalid
ownership, missing citations and other refusal reasons cannot use this fallback.

A plan plus a return report does not certify every planned action. A bare return
does not supply routine details or a new intention; the actual plan/report must
be cited, and a question remains a question. Numeric event clocks require stated
source timing, with equivalent 12/24-hour representations allowed. Recording
timestamps do not supply missing clocks. These conservative checks are not a semantic verifier;
source-faithful wording and abstention are part of the model contract.

`event_time_evidence` names a newly offered owner's message and its literal time
phrase. The server resolves that phrase against the original message timestamp.
For a directly reported personal deadline, the extractor can reconstruct a
missing timing citation from one cited sentence. The owner, task and full
calendar date must agree with the proposed memory and the day must be after
the source day. This can correct an erroneous past-event classification.
The normal day-precision rule applies. End of day is an internal expiry
anchor and does not mean the user gave a specific hour. Partial dates,
questions, conflicting timing receipts and conditional clauses do not
qualify for this repair.
The model's proposed clock never supplies missing precision. Day-only timing
retains day precision in storage and rendering; unknown occurrence time stays
unknown. Recording age is labelled as recording age rather than event age.
Quoted evidence and timing anchors are rechecked before queued writes and
downstream use. New semantic receipts participate in revisions without changing
ordinary historical hashes. The extractor's base prompt is compacted so the
new checks fit small contexts without displacing every new turn.

Past-event weekday phrases resolve backward from their source. A bare weekday
can refer to the source day. Explicit “last Thursday” always refers to a
previous Thursday. Recall packets expose a day-only value as `event_date`
with day precision, give original messages their own sent times, and keep
`recorded_at` for the memory write. An unqualified legacy midnight does not
supply a clock time. An explicitly supported midnight retains minute precision.

## Original exchanges and reported outcomes

For short exchanges about a request, the collector can retain the original
request and the user's acceptance or counterproposal together. An assistant
acknowledgment can locate that exchange but cannot stand in for the user's
words. On a matching agreement question, direct history can supply the
intervening offer and reply. A suggestion alone leaves acceptance open.
Without that history, a saved counterproposal still only shows what was
requested. Missing evidence cannot establish what either person agreed to.
An extractor citation that also includes part of Aiko's acknowledgment
can locate the request and response. The saved account still cites the
two complete user messages. A recalled pair must survive clipping and
source checks before it can supply a direct reply. The same checks apply
to a joint trial and the user's reaction, which can remain an event even
when the collector proposed an ongoing preference.

On recognizable questions or corrections about a past conversation, the
relevant-context builder first checks retained messages in SQLite. It reads at
most 400 rows from the user's own sessions, within the referenced date window
or the recent 14 days. Overlapping words in user messages and nearby dialogue
identify up to two likely exchanges, which are presented with actual local
message times in the existing prompt budget. The lookup uses no model call.
The trace records the original message IDs that fit. A bounded lookup can miss
paraphrases and older exchanges, which are still searchable through
`conversation_history` and semantic recall.

Routine retrieval gives a small ranking advantage to original user messages
and to past-event reports with current user-source receipts. A validated
conclusion linked to a prior plan weakens that plan's rank when both are
candidates, and the prompt labels the old entry as an intention with a later
report. This preserves distinct plans and their history. Second-thought cues
decline obvious unsupported clocks or parts of the day copied from the
assistant's reply, and the surfacing instruction asks for original evidence
before repeating factual details.

## Summary clauses and state freshness

Topic summaries consist of up to four short, source-cited clauses, each scoped
as history, current state, intention, reported pattern, interpretation or world
knowledge and naming its subject. Unchecked aggregate prose is not stored.
Structural admission checks cite only offered sources, preserve source roles,
refuse intentions as history, require explicit recurrence for reported patterns
and decline unsupported current-state wording. Current states require a fresh
ongoing source and cannot ignore a later overlapping resolution report. Their
summary receipt expires within 24 hours without new evidence. This is an upper
freshness bound, not proof a state remained true for that interval.

Whole bounded source records replace clipped prefixes that could lose trailing
exceptions. The source packet and semantic fingerprint are checked after the
model call as before. A format version invalidates old derived-summary caches
once; it does not add an observation or confidence vote. Structured output uses
at least 512 output tokens so citations do not starve the prose. No extra model
call is added. Expired ongoing memories stop presenting themselves as current
in routine retrieval; historical worker views mark current applicability unknown.

## Preserving distinctions during a merge

A close embedding can propose a duplicate even when swapping two people or
changing a count alters the fact. Before suppressing a new write, the store
compares explicit quantities (including common English number words), their
immediate units and bounds, changed possessors attached to the same word, and
words exchanged within otherwise matching phrasing. Both consolidation workers
check each pair of sources and compare each source with the proposed summary
before archiving a row. A veto keeps the records separate and leaves their
confidence alone.

For a reported preference, the store also compares the cited wording when
it states a preference, condition, replacement or reason. This can preserve
an exception or withdrawal even when the vectors are identical. Repeating the
same evidence with different capitalization or final punctuation can still
merge. Preserving both statements does not decide which one applies now.

The comparison reads existing memory text directly. It can retain redundant
paraphrases and can miss role changes when the sentence is substantially
rewritten. It also cannot reconstruct a previously suppressed write.
`python -m scripts.memory_merge_replay` exercises both distinct facts and
genuine duplicates using fictional SQLite stores and local embeddings.

## Source-linked participants in memory merges

Newly admitted, source-backed inline and extractor notes may carry
`metadata.participant_observation`. Each populated role is a character range
within the first quote in `claim_fidelity.sources`. The message ID and revision
bind those ranges to the original speaker and wording. For “I handed Aiko’s
notebook to Jules,” the five spans capture “I,” “handed,” “notebook,” “Aiko,”
and “Jules.” Ownership here means the possessive wording in that report.
The source role supplies the perspective for “I,” “my,” and “your.”

For short first-person reports of seeing, trying on, borrowing, renting
or buying an item, the extractor can keep the reported event even when
the item's owner is unknown. Once a single reported citation passes
admission and covers the item in a supported whole-message action, the
worker uses the speaker's action wording and checks the resulting past
event again. It quotes “for myself” in the speaker's own voice. A name
after “from” records the source, a name after “for” the beneficiary.
Neither establishes ownership. A later purchase can coexist with a
prior loan or sighting. The merge check also distinguishes different
sources, beneficiaries and stated locations.

For a short follow-up such as “I bought it”, the worker looks back up
to eight messages in the same session, using only text offered in that
extraction. It needs one supported earlier encounter and a continuous
exchange of short reactions or acknowledgements. A competing item or an
unrecognized intervening turn leaves the purchase unassigned. A proposal
citing both reports can produce two past events within the usual write
limit. A loan from an earlier extraction is context only and isn't written
again. The purchase cites the new action first and keeps the earlier
message as evidence for the item alone. It doesn't inherit a seller or
event date. A change to either message invalidates the link at recall.

The usual scratchpad and promotion rules still apply. The model decides
what matters enough to propose. Complex reports outside these short
English forms keep the ordinary extraction and evidence checks.
`python -m scripts.participant_memory_replay --items-only` checks the
saved wording, role spans and separate events with an isolated local
worker, then simulates use and elapsed time for the promotion worker.
Use `--references-only` for delayed purchases, including an extraction
between the loan and purchase and a two-item ambiguity check.

The observer runs after ordinary admission, for a single literal citation of
a whole short message with a reported basis. It recognizes a limited set of
direct English active and passive actions. It can retain the action and item
in “She repaired her notebook” while leaving both identities open. Plans,
quoted dialogue, and unsupported constructions can still yield ordinary notes.
It adds no model call or database migration. Older notes can lack this field.
A content rewrite removes it. At write-time deduplication and during background
consolidation, the store checks the cited speaker, message revision and wording
before discarding a duplicate or archiving a source.

A proposed merge needs compatible participants, action, and item wording. A
house key and a shed key remain separate. “Her thermos” and “Mia’s thermos”
retain their respective evidence. Two independent reports with unresolved
personal pronouns stay separate even when they sound alike. Two generic
descriptions such as “I repaired the kettle” and “The kettle was repaired by
me” can still merge. First and second person refer to participants in the
cited conversation. A scoped declaration such as “Elizabeth (aka Liz)” can
support a mention of Liz in the same role. The survivor must retain the
declaration. Familiar spellings alone do not establish an alias.

This check can veto a merge proposed by the existing similarity, time and
origin rules. Both consolidation workers retain the surviving source-backed
wording for these merges. A legacy row can join an attributed row only when
both cite the very same report with identical memory text; the attributed row
must survive. An archived copy cannot absorb a fresh attributed report, and
an edit to the survivor during consolidation keeps the other source active.
Pairs without participant receipts use the ordinary checks.
`python -m scripts.participant_memory_replay --merges-only` exercises the
production write path and a receipt-free control using local embeddings.

## Recalling a reported action in chat

For a short, single-source report, ordinary recall can show the speaker's
original sentence in place of the saved paraphrase. It checks the message,
speaker, session and revision against SQLite. “I washed her thermos” can
establish who washed it while leaving the owner open. “Your thermos” refers
to the listener in that conversation. A later clarification can supply a name.
The same participant reader handles supported action sentences retrieved
directly from chat. A message and a memory citing it appear together only once.

The source message supplies the time of the conversation. A verified timing
phrase supplies the event date or clock time at the precision originally
given. When someone asks when they mentioned an errand, Aiko can recall that
conversation time even if the errand itself is undated. A question about the
errand alone usually leaves the message timestamp out. A relative phrase can
still need its original conversation date for interpretation.

Fast memory lookup includes the verified original report alongside the stored
note when available. Existing notes with qualifying source receipts work
without a migration. Multi-message accounts, edited notes and unsupported
constructions retain their ordinary handling. The replay
`python -m scripts.reported_action_recall_replay` compares responses to
fictional everyday questions using the same selected memories.

For a direct question about one short personal account, Aiko can answer from
the complete words that reached the prompt or a conversation lookup. The
reply checks the source again in SQLite and switches speaker perspective
once. This keeps the person who acted separate from each object's owner,
the person who waited separate from the person who went first, and a
reported action separate from any suggested reason. Aiko can say what she
remembers even if another part of the question is unresolved.

When the question also asks which option Aiko prefers, the normal reply
model makes that choice. The verified part about the speaker is composed
separately. No extra inference, search, or memory write is scheduled.
This direct rendering covers a limited set of short English statements.
An empty literal search alone doesn't cancel a complete account already in context.

When several complete reports reach the reply, it checks the original
speaker, session and text for each one. The order comes from message times
with message IDs breaking ties. Retrieval rank and repeated citations carry
no extra weight. A second account can supply a reason. Repeating the action
alone leaves that reason intact. A correction can retract it without naming
another reason.

For short first-person explanations, the collector can keep the whole
statement, including an explicit reason after a leading question. A taste
mentioned as the reason for a particular decision needn't be a general
preference for the option. For direct questions about the original reason,
the factual reader can match an exact action and object in verified
reports and distinguish the first explanation from a later correction.
More complex wording stays with the reply model. The same turn can remind
it to leave the reason open when only a different choice is explained.

For two clear reports about the same preference, Aiko can keep an exception
with its condition, distinguish one past choice from a change of mind, or
acknowledge that two accounts leave her unsure. For a short action involving
two objects, she can follow up to three explicit updates to who acted or who
owned either object. These answers use the source words in reply perspective.
They don't rewrite stored memories. Ambiguous references, more complicated
updates and requests to speculate stay with the conversational model.

For short explanations attached to a durable fact or preference, the
reader can use the verified original sentence to distinguish a correction
from an additional reason. Repeating the same bare action before or after
the explanation adds no motive and doesn't withdraw one. Aiko still makes
her own choice when asked to pick an option alongside the recall question.
If the evidence doesn't resolve it, the conversational reply gets a reminder
to separate her choice from what the speaker actually said.

When two consecutive user statements in one collection window describe an
attachment and explicitly correct who acted on that same object, a proposed
fact or event citing either statement in full can become one attributed
account. Both original messages are checked on admission and each is cited.
This preserves both owners even when only the actor changed. A complete
collector response that overlooked both statements can recover one such
pair if the second report explicitly contrasts the two actors. Recovery
comes after the model's proposals, within the same admission and write
limits. A malformed response, partial citation of the pair or question
doesn't trigger recovery. When a complete paired note surfaces, both
verified quotes are available to the account reader even without a
conversation search. Clipping the note withholds the pair.

When a proposal combines separate accounts of personally meaningful
interactions, the collector can separate them if every citation supports
its own complete account. Each event competes for the usual write budget
and goes through admission independently. A later question can distinguish
the occasions by a specific detail. A feeling on one occasion creates no
standing instruction to repeat an action.

Run `python -m scripts.personal_account_replay` to compare controlled notes
with ordinary capture and delayed chat in independent fictional stores.
Run `python -m scripts.account_changes_replay` for delayed questions with
two reports, including checks that split the evidence between chat context
and a real lookup result.

## Historical review

`scripts/review_memory_quality.py --output <private-report.json>` opens SQLite
read-only and prepares bounded source-linked review cohorts: repeated commitment
sources, deadlines missing timing receipts, plan wording classified as events,
claim overreach and active personal concepts with incompatible direct sources.
Optional `--concept-ids` selects particular concepts. Flags are nominations for
review, not errors, prevalence estimates or proof that all alternative support
failed. Cluster references inspect the representative, not historical membership.

The local review artifact is ignored under `tmp/`; personal source text is not
copied into tracked documentation. Source-less legacy records stay unknown.
Confirmed source meaning, user corrections and the owning lifecycle APIs should
guide any later repair, preserving originals and avoiding a global confidence or
status rewrite. The review tool never updates live memories or concepts.

## Validation

The representative timing selection passed 459 tests and 81 subtests; promise
consumers passed 78 tests and 25 subtests. The memory/summary/concept selection
passed 733 tests and 94 subtests. Final source-edit, timing, summary and review
checks passed 68 tests, and the review CLI's affected tests passed. Full lint
passed. Subprocess coverage explicitly checks the read-only CLI beyond static
import selection. Tests use isolated stores and controlled model responses;
these results do not certify the semantic quality of future model output.

Restart the backend, then review a fresh source-linked cohort. In particular,
check genuine commitment retention, ambiguous time abstention, missing important
memories and correctly preserved contexts alongside false admissions. Historical
review flags must not be treated as fresh post-restart generation failures.
