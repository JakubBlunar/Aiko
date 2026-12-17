# What the archive can answer, 17 December

Follow-up to [the fifty investigations](independent-thinking-2026-12-16.md).
All conversations and users were fictional. The local Ollama model was
`tranhuythang9999/deepseek-v4-pro-9b-heretic:q6k`, with
`qwen3-embedding:0.6b` where needed. Repeating cases at seeds 71 and
127 checks stability. These are isolated results, with no ordinary-use
decision or change to shadow ranking.

## CN69 · A date, an account or neither

[Account gap replay](../../scripts/account_gap_replay.py) reopens a
fictional history four days later, indexes original messages and asks
about both the day and the event. Two activities each have an affirmative
report, an explicit negative, an undated action, an empty archive and
a tool that raises an error. Check both the chosen tool and the saved reply.

At 127 the old reply denied earlier disclosure in both undated cases and
one empty case. One failed lookup brought a kettle into the pottery story.
An initial wording change even promoted the conversation date to the
occasion. The final hint separates the date from the action and treats
a topic match only as a reason to consider partial evidence.

Across both seeds the eight dated answers preserved polarity, four
undated answers retained the action without inventing a day, and four
empty and four failed lookups made no claims about missing conversations.
One empty answer only addressed the date and one reply repeated the duet.
The wording remains up to Aiko. These checks cover named occasions with
a two-part question. They do not measure unrestricted conversation.

## J14 · What I requested and whether it helped

[Support history replay](../../scripts/support_history_replay.py)
used a fresh store per case. The ordinary response-mode provider
read the original dated messages after reopening. At seed 71 the
original model gave the same invented reassurance in eight histories,
including a disappointing trial and an empty archive. The first
combined prompt retrieved the right records but still added feelings
or turned missing feedback into a denial.

The short factual path now answers both parts of an explicit request
and effect question in the same pass. Ten scenarios distinguished a
benefit, a miss, a trial, tentative feedback, a different listener,
a diversion, no history, an outcome without a request, a work report
and a home report. All ten gave the supported reply and source IDs
without a model call at both seeds. This is a deterministic check
of the normal turn, not twenty independent language samples.
A different request, subject or longer conversation can still need
interpretation. Ordinary support remains Aiko's choice.

CN69 and J14 together passed 192 focused and 265 selected tests with
345 selected subtests. The latter included the normal turn runner,
implicit need and the factual readers. Lint passed.

## CN87 · Remember the plan without assuming the visit

[Continuity replay](../../scripts/continuity_days_replay.py) with
`AIKO_SEPARATE_CHATS=1` and `AIKO_REPLAY_GROUP=plans` uses two collection
windows and a later normal turn from notes, full history or an empty
archive. The two locations each have a prerequisite update, an explicit
visit, a suggestion and a separate group of visitors.

At 127 the market proposal described Aiko's supposed preference instead
of the plan. It was refused. The collector also skipped the visit.
Notes alone answered four of the six first-person cases. A reminder
on eligible new turns now highlights the speaker's own conditional
activity or separate dated result. It adds no calls and admits nothing
by itself. The wording excludes common state predictions.

At both 71 and 127 all six first-person cases kept their conditions
or tentative status and only the two actual visits supplied completion,
with both notes and full history. These are repeated fixtures. An
unrelated visitor control at 71 exposed an actor error in storage.
That test and the empty archive need separate checks. No change to
reminders, commitments or Aiko's choice to take an action.

## CN87 · Who made the plan and what changed later

Repeat the separate-chat run with `AIKO_REPLAY_GROUP=visitors,plans`.
The additional cases change the subject of the same conditional plan
between a relative, the relative and the speaker, and a club. At 71 the
original collector added the speaker to the neighbors' market visit
and the club's museum plan. The original reply sometimes asserted
that the visit never happened.

The collector now retains the original named group in short, fully
cited conditional reports. A narrow joint visit check can quote a
matching report and leave agreement and attendance open. Multiple
accounts and changed sources still require evidence review.

The first fix got the answer right but missed a false memory at 127.
“The road reopened on Monday” became confirmation that a relative
visited the museum. The existing weekday reader now also keeps simple
dated changes of state in the speaker's words. This requires a whole
message and a reported past event. Tests include a delivery, weather
and opening times. Qualified and compound statements stay outside
this shortcut.

At both seeds all 11 histories retained the original participants
and separate update in storage. All 44 notes-only and full-history
answers kept the distinction through the factual reader. Only the
explicit visit reports established attendance. The 22 empty-archive
answers left both parts open. These are matched comparisons on the
same scenarios. More involved updates still need ordinary observation.

The combined focused run passed 359 tests. The final affected run
passed 401 tests and 345 subtests including the extractor, admission,
recall and turn runner paths. The sets overlap. There was one existing
Starlette test client deprecation warning.

## CN74. Comparing adjacent collection windows

The inline writer and collector sometimes described the same fully quoted
change as a preference or ongoing state and a past event. At seeds 71
and 127 the final 16 full-window trials each retained one relevant note.
The venue move survived once at either end of 30 messages, as did the
first independent action, project milestone and future plan. No increase
to the admission limit or extra model call.

In eight two-window histories the second pass saw all four first notes
that actually existed. Both reversals survived in order. At 127 hiking
and driving stayed distinct. At 71 the initial hiking preference was
absent in that pair. Both location corrections reached the right current
location, but neither initial location was stored in this run. A traced
repeat at 71 kept both preferences and showed an empty first batch for
the location. Regression tests exercise actual replacement, stale
citations, distinct occasions and omitted revision targets. Collection
itself remains variable. No historical cleanup.

Run scripts.notebook_window_replay with and without AIKO_REPLAY_GROUP
set to successive. The affected selection passed 212 tests across the
collector, inline capture, store, admission, integrity and revision paths.

## CN86. Recovering a source and remembering a reason

A legacy note about study music stayed uncited next to a second note
quoting the same preference. In scripts.notebook_evidence_replay with
AIKO_REPLAY_GROUP=CN86, both exact claims gained a citation in place at
both seeds. All ten narrower, contrary and one-off examples left the old
note provisional. The 28 notes-only and full-history answers followed
the source. All 14 empty archives left the preference open. One empty
answer added an unsupported aside about tea.

In scripts.evolving_memory_replay with AIKO_REPLAY_GROUP=leading the
collector previously borrowed a motive from a reply. In another run
it added an unsupported comparison to competing travel options. After
the change all ten stored cases kept the reported action or explanation
without the extra preference. The ten notes-only and ten full-history
answers distinguished supplied reasons from missing ones. The ten empty
controls left the reason open. Aiko still chose an option separately.

In scripts.continuity_days_replay with AIKO_REPLAY_GROUP=decisions and
AIKO_SEPARATE_CHATS=1, the baseline borrowed the bus fare to explain a
ferry trip. A further case borrowed the kettle price for an awning
bought to shade a porch, even with both sources present. At 71 the
model also mislabeled the purpose's basis. The collector can now recover
the exact whole decision from that mislabeled proposal. The final rerun
of the purpose case at both seeds used the verified reader.

Across seven cases at both seeds, all 14 notes-only and 14 full-history
answers gave the supported reason, distinguished an explicit correction
or left the answer open. The 14 empty controls supplied no motive.
Editing out the first explanation after collection kept it out of the
answer. These tests use short English accounts and do not establish that
every first explanation will be captured or retrieved.

The final 277 focused tests and 569 affected tests overlap. The affected
run included 355 subtests and the existing Starlette deprecation warning.
Both selections exercise the leading-question safeguard, including the
recorded reason for falling back to the speaker's words.
