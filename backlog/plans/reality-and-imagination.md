# IM23. What Aiko knows, what she experienced and what she imagined

Proposal, 15 December 2026. Source review at `22a95481` and isolated exploratory replay.
The design below records the original baseline. The first implementation and
remaining gaps are tracked here and in the [immersion backlog](../personality/immersion.md).

## Active implementation sequence

The [original six-step plan](#proposed-delivery-order) remains the design reference.
These four follow-ups build on the private shelf and the first public catalogue.

1. **Durable knowledge boundaries.** Follow public facts and research reflections
   through consolidation, digest, recall and personal concept evidence. Check
   retraction as well as a genuinely expressed preference.
2. **Evidence of experience.** Distinguish a credit, an unread copy, reading
   selected text, progressing through a whole file and reaching its end.
   A reaction needs accessible content. Check stale receipts and namesakes.
3. **Independent discovery.** Let Aiko explore real references and return to
   something that catches her attention using existing idle opportunities.
   Preserve unrelated activity, stopping and passing. Keep titles separate
   from a claim of having experienced a work.
4. **Richer world knowledge.** Expand checked coverage across music, cinema,
   anime, art and geography. Verify the direction, identity and provenance of
   every relationship. Keep private reading local and preserve search consent.

Record checks and remaining gaps with each phase. A replay exercises a path
with fictional conversations. Ordinary idle habits still need ordinary use.

**Phase 1 checked.** Fictional search replay at seed 71 retained one sourced
composer credit and a separate attributed museum report. Focused tests
exercised consolidation, digest source capture, legacy evidence and meta
dependencies with alternate personal support. The affected selection passed
181 tests, including small-window summary continuation. Summary wording is
guidance. It cannot certify every generated paraphrase.

**Phase 2 checked.** [Reading replay](../../scripts/reading_access_replay.py)
ran eight cases each at seeds 79 and 113. Both initially claimed familiarity
with a book known only by title and credit. Direct listing and progress
answers now use checked source scope. Four generated impressions reacted to
the supplied passage, including a namesake. One inferred that people who
stood still seemed not to hear a bell. Interpretive wording remains a review
point. Whole-file completion and edited receipts were tested in a disposable
apartment. No real library was used.

**Phase 3 checked.** [Idle discovery replay](../../scripts/idle_catalogue_replay.py)
used seeds 71 and 89. At first two intended browsing steps went to the shop.
Separating the intention from the shopping instructions gave four catalogue
choices in four directed trials, two stretches on rest intentions and two
unrelated free choices. No offer in four withdrawn or other-person controls.
The saved journal was checked after reopening. One drawing simulation diverged
during the first affected run, then passed alone and in the 142-test rerun.
Spontaneous frequency is still for ordinary use.

**Phase 4 checked.** [Catalogue replay](../../scripts/world_catalogue_replay.py)
ran 15 cases at each of seeds 79 and 113. Twenty checked answers covered
roles, wrong media, shared credits, access and the difference between one
river outlet and a longer route. Ten generated picks used listed titles and
none claimed prior experience. Two left out the creator. Stronger formatting
instructions produced apparent viewing memories in another trial, so the
original imagination guidance stays. The expanded sample also passed the
directed idle replay. This is a curated offline set with source links and
check dates. Live providers, full adaptations, actual audio access and
spontaneous use remain separate questions.

**Phase 1 follow-up.** Two insertion tests reproduced evidence loss before
consolidation. With exactly equal vectors, SQLite now retains both sources,
two different claims from the same source and an independent reflection
alongside a research derivative. Exact repeats still deduplicate. The final
focused run passed 53 checks and the representative affected run passed 253.
The isolated composer and museum search replays retained the original split.

## First implementation and follow-ups

The [normal-turn replay](../../scripts/reference_replay.py) ran using
`python -m scripts.choice_chat_replay --dated-cases reference_replay CASES --seed 127`.
Before the changes, the 19 original turns reproduced false authorship, invented
retail availability and a claim of hearing an unprovided track. A first revision
missed the supplied manual when the question used a different determiner.
Matching the model identifier restored the supported answer.

With the revised code, 27 turns at each of seeds 127 and 137 on local Qwen
3.5 9B produced 40 checked replies and 14 generated replies. The checked
replies include recovering the fictional credit after a session change,
distinguishing a separately reported copy and leaving a missing composer's
name open. These exercise application decisions, not independent LLM judgment.
Both shelf choices picked the only readable option. Both generated responses
to a passage mentioned the whistling kettle without revealing the withheld
fox. These use synthetic shelf items, isolated stores and no external search.
The [import integration test](../../tests/test_book_import.py) separately
checks actual preview, SQLite persistence, inspection and a forced idle read.
A follow-up at seed 91 covered the missing and reported composer, a user-created
island and a town Aiko named in a prior creative exchange. All four were
checked answers. The earlier messages were supplied to the fixture.

The PUBLIC replay set uses [catalogue records](../../app/core/conversation/public_works.py)
with publisher, library or museum URLs. At seeds 127 and 137 an invented
song stayed distinct from an identically titled Beatles song. The composer
and the book link were correct and the unknown translator remained open.
The generated recommendations included a plot description beyond the credit
record. At seed 91 after a guidance adjustment all three choices included
a title and creator and explicitly framed the association as imagination.
Their phrasing was repetitive. This is a small example with a fixed set of
choices. No external lookup or audio playback happened in replay.

A combined run of CASES and PUBLIC at seed 123 exercised 35 turns including
three follow-ups. Ten responses were generated and 25 were checked replies.
The generated shelf response reacted to the kettle and did not reveal the
following passage. Three recommendations paired a real work with its creator
and imagined an association. This is a local turn replay with tools disabled.
Search dispatch, admission and idle execution have separate fixture tests.
It does not show autonomous book selection in the running installation.

## Continuous private reading

The [library replay](../../scripts/library_replay.py) uses a separate, reopened
world with three synthetic works. Run it with
`python -m scripts.choice_chat_replay --dated-cases library_replay CASES --seed 79`.
At first, an unfinished book elicited an unsupported prior intention. One
guidance revision instead selected an unopened book to resume. After scoping
explicit requests to the matching shelf records, an unlabeled count led to
a claim about chapters. The choice prompt now carries reading status. Exact
progress questions retain the passage unit.

On local Qwen 3.5 9B at seeds 79 and 113 the final seven cases repeated the
same outcomes. Of the 14 replies, four were checked by the application and
ten were generated. Both runs recovered passage 13 of 14 after reopening,
reacted to a wax key without mentioning the later bell, left an unopened
book's contents alone and discussed pebbles in a finished work. The free
choice picked the finished book. Each narrower choice had only one eligible
candidate and could pass. No tool calls, live library or online search were
used. Independent idle selection across a real library remains unmeasured.

[Integration tests](../../tests/test_book_library.py) separately exercise
an explicit whole-file import, forced idle reading, a bookmark, switching
seats, continuing across the old selection limit, a stale receipt, duplicate
imports, rollback and blocking a private query before the search provider.

## Public relations and access, 15 December 2026

The [optional catalogue path](../../docs/idle-workers.md#public-catalogue-access)
uses existing research records. Relationships are directional, shared IDs can
support a comparison, and no inferred similarity becomes a fact or a taste.
The initial controls reproduced invented listening, sonic comparisons and a
false shared credit when names matched but identities differed.

- Run `python -m scripts.choice_chat_replay --dated-cases public_relation_replay CASES --seed 181 --temperature 0.45`
  with local Ollama. On the 12 fictional turns Aiko used a shared credit,
  declined to equate namesakes, kept listening and favorites open and
  imagined a scene from a title. The namesake response is a checked answer.
  A follow-up about hearing either piece needed the previous credit as context.
- `python -m scripts.search_answer_replay --case catalogue --seed 71 --no-extractor-thinking`
  used a simulated tool response, normal turn, real local models, isolated SQLite,
  post-turn distillation and extraction. One public credit survived. No personal
  memory was created. The live API smoke check used only fixed public subjects.
- In six local subject-worker trials, neither settled exchange saved a question
  (one pass and one rejected fragment). With a stated interest in a composer's
  teacher, two of four drafts were accepted and two were phrases. These
  trials stopped before dispatch. [Regression tests](../../tests/test_public_relations.py)
  cover the next step including failure, expiry, an unavailable parent and no
  second hop.

### Curiosity drafts

[Paired worker replay](../../scripts/curiosity_draft_replay.py) used local
`baytout3/qwen3.5-uncensored:9b` with temperature 0.6 and 80 output tokens.
Run `python -m scripts.curiosity_draft_replay --seed 211` and repeat with 241.
Each pair changes only Aiko's expressed interest in the last reply. At
`9cc0cbb4`, four of eight interested drafts were phrases and four were
passes. Two of eight settled controls produced unnecessary questions.

With the exchange last and a choice between a direct question and passing,
all eight interested cases saved a question and all eight controls passed.
The additional `--held-out` cases with seeds 263 and 283 covered materials,
a live performance, geography, pen names and time spent creating a work.
All ten interested cases saved a question and all ten varied controls passed.
All 36 model calls finished. These are development samples with repeated
fixtures. The replay checks the in-memory write and the public query filter,
without dispatching any searches.

**Still open for meaning.** Of the 18 stored questions, 16 kept the specific
gap. One widened a question about a particular technique to learning composition.
Another asked when a book was written instead of whether its author had used
another name. Keep reviewing both the form and the meaning of drafts.

Watch whether interesting questions get lost as fragments, whether alias
collisions or editions confuse identity, and whether a shared credit tempts
her to invent a reputation or a history with a work. Keep cross-worker checks
open. Before adding another provider, test a real access contrast such as
reading selected lines versus seeing a credit, and keep the original receipt
available through later summaries and revisions. No music playback is implied.

## Internet discovery pilot

**Art catalogue, 15 December 2026.** [Replay](../../scripts/museum_replay.py)
used local Qwen 3.5 9B at seeds 71 and 89 with eight fictional situations
each. Initially just one of four directed intentions picked the online route.
Listing the museum actions beside the offline catalogue and shop gave four
topic-matched requests, two saved choices, two dismissals, two stretches
and two unrelated open choices. The four withdrawn or other-person cases
offered no online search. Each trial used one normal planning call. Requests
were intercepted with fictional results and the shelf checked after restart.
A separate manual API check for `rainy day` accepted three public-domain
painting records. The query also matched other media. It proves no theme.
[Current controls and limits](../../docs/aiko-room.md#public-recommendations).

**Looking at a reproduction, 15 December 2026.** [Replay](../../scripts/museum_vision_replay.py)
used the same two local seeds in seven situations each. A single fictional
title covered different images. All eight successful views identified the
shape and colours after reopening the database. Some descriptions placed a
left-hand circle higher than it was. Four of those views varied Aiko's own
taste for saturated colour. One reaction found the empty space calm and
slightly oppressive, another compared the disc to a digital icon. No verdict
was assigned. Two invalid images and two disabled cases retained listing-only
answers. Both rest intentions chose stretching. Disabling images still allowed
a separate text search. No viewing rate is inferred from directed intentions.

A separate manual check with the public reproduction of
[Paris Street; Rainy Day](https://www.artic.edu/artworks/20684/paris-street-rainy-day)
found the green lamppost but embellished its light. Asking for observable
features produced a description of the wet cobbles, still with a subjective
simile. Keep checking how well impressions stay separate from visual detail.
Neither run used personal data or saved an opinion in the live installation.

**Visual detail and impressions, 15 December 2026.** The
[paired replay](../../scripts/visual_detail_replay.py) used local Qwen 3.5
9B, seeds 71 and 89, six fictional situations and four distinct pictures.
At baseline (71, first four cases) three museum details included an
evaluation. None of the four image notes reached storage. Two inspected
drafts used invalid JSON. Asking for structured summaries fixed syntax
but still let a suggested story enter the visual account.

In the final run all twelve museum details left personal reactions in the
separate field. Both seeds saw the cat only when it was drawn and offered
a story when invited. Both recognised a face as a resemblance. For the
same sailboat one response found quiet where the sender felt lonely.
All twelve attachment notes persisted in isolated stores with a literal
visual excerpt. The sender's association and authorship stayed in attributed
caption excerpts. An unsupported guess about the boat being virtual was
discarded without losing the observation. This exercised the attachment
pass, actual chat block with a fictional persona, local reply, distiller
and memory write with a stand-in embedding. It did not test later retrieval.

An extra control uncovered an unsupported virtual classification from a
generic caption about a picture in the park. The final metadata check
replayed the twelve captured drafts. All twelve visual excerpts survived
with unknown medium and subject. An explicit outfit caption stayed quoted
with both participants named, though the model sometimes omitted optional
identity fields. Check those fields in ordinary use before relying on them.

Two separate public-image checks on *Paris Street; Rainy Day* kept
impressions of quiet and intimacy apart from pedestrians, umbrellas and
cobblestones. Keep observing fine detail. The model called an orange
circle yellow in one seed and placed it low in a conversational reply
despite its position near the top. An exact excerpt establishes what
the vision model reported, not pixel accuracy.

**Choosing from the museum shelf, 15 December 2026.**
[Recommendation replay](../../scripts/painting_pick_replay.py) used fictional
listings and viewing notes after reopening each database. Both local models
invented a viewing in the listing-only baseline. With the bounded choice,
DeepSeek V4 Pro 9B Heretic Q6K and Qwen 3.5 9B each ran twelve situations
at seeds 71 and 89. All 84 visible replies matched the saved transcripts.
The 36 eligible picks used one model call apiece. The twelve unsupported
or ambiguous requests and 36 immediate follow-ups needed none. A viewed
but unsaved work stayed eligible. A changed image lost its old observation.
An absent reaction stayed open. With two views, the pick of *The Silent
Orchestra* led to the blue arcs from its own note.

This tests selection and immediate English follow-ups using supplied notes.
It measures neither vision quality nor spontaneous browsing. Wording is
bounded and a reaction can repeat if asked about immediately. Keep broader
conversation, later references, idle catalogue reuse and other media open.

**Music catalogue, 15 December 2026.**
[Replay](../../scripts/music_discovery_replay.py) used local DeepSeek V4 Pro
9B Heretic Q6K and Qwen 3.5 9B at seeds 71 and 89 with intercepted requests
and fictional listings. Initially the short tag jazz failed the minimum
claim length. Checking the exact outgoing tag query while checking the
raw tag against private reading preserved the existing safeguards.
Distinct action descriptions helped separate finding a recording from
looking up a composition.

Across 32 idle trials the eight directed searches used the intended tag
and entity type. Four dismissal intentions cleared the list. Two of four
save intentions kept a reference, one went shopping and one chose sketching.
The remaining offers could lapse. All four rest cases chose stretching.
Other-person and withdrawn tastes offered no music search. The four
unprompted cases did something else. Keep spontaneous discovery open.

In the initial chat baseline even an empty shelf prompted a purported saved
recording. Afterward, 48 conversations after reopening disposable databases
produced 80 replies matching their transcripts. A same-title recording and
work carried distinct credits. No listening, sound or liking was inferred.
Tests covered an explicit pass and ambiguous identity. The public service
and everyday choice rate remain unverified. Keep later references, broader
phrasing, explicit links between works and recordings and actual listening
separate. [Current controls](../../docs/aiko-room.md#public-recommendations).

**Following the same pick, 15 December 2026.** The first
[painting replay](../../scripts/painting_pick_replay.py) at seed 71 lost
the work after one correct answer. Aiko described a streetlight absent
from the observation and supplied a gallery location from a listing.
An early [music replay](../../scripts/music_discovery_replay.py) also
lost the source when text cleanup split a smart apostrophe inside a word.

The final chat-only runs used local DeepSeek V4 Pro 9B Heretic Q6K at
seeds 71 and 89 with separate fictional shelves. All 134 replies in 62
conversations matched the saved transcripts. Of the 14 new conversations,
12 continued through credits, observations, reactions or links without
another model call after the pick. Two switched to a paper kite and let
the painting go. Tests cover a changed or interrupted answer and expiry.
This uses consecutive questions in the recent window. It does not cover
later callbacks after a detour or an arbitrary paraphrase of a selection.

## Independent associations, 15 December 2026

A brief observation of a change, sequence or arrangement can suggest a
connection even when the descriptions use different words. Direct answers,
explicit invitations, specific callbacks and other active needs keep
priority. The existing reply pass can consider up to three details from recent remarks,
already recalled original words and at most one current reproduction note.
It gets the origin of each detail. A listing supplies no visual observation.
There is no background scan, extra recall or new concept edge. The current
reply uses one structured call. If both alternatives fail validation, a
single recovery asks just for a response to the observation with the
numbered details and recent dialogue removed. Transport failures and
truncated answers don't trigger that retry.

In early [fictional replay](../../scripts/independent_association_replay.py)
the model tried to connect a timetable typo to a painting through an
invented story about someone rushing. It also tried to connect unrelated
objects through a generic feeling. The model drafts a response to the observation
independently of the optional comparison. Checks on the selected source,
distinct words from both sides and references to other candidates limit
unsupported elaboration. Only the delivered line
enters the transcript. A direct retraction could still leave the old story
visible to ordinary generation, so the next simple observation can use the
existing imagination-only reply without that anecdote.

The local DeepSeek V4 Pro 9B Heretic Q6K replay used 18 fictional
situations at seeds 71, 89, 127 and 153. All 72 replies matched storage.
After one reply implied direct sight, the 40 eligible turns were repeated.
That line changed to an imagined comparison. All 40 again matched storage.
By transcript review, nine expressed the earlier connection, including
the movement of wheat and a stadium wave. Ten explicitly passed, including
all four chances to mention a viewed painting. The remaining 21 selected
a source but didn't clear the wording checks. Twelve of the 40 needed a
second call and two ended with the generic acknowledgement. Keep the
cost and the rate of rejected comparisons under observation. A valid
paraphrase can miss the word check. Words alone cannot prove meaning.

Outside this path the ordinary model sometimes gave a scratch an invented
history, supplied a spelling error nobody described or returned to the
earlier story after a pivot. Follow up separately on grounding ordinary
replies. These runs used fictional history and test viewing records.
They don't measure how often this happens in everyday use.

### Direct descriptions and repeated images, 15 December 2026

At `ac7adbe5` the first six direct-description fixtures ran twice
(seeds 71 and 89) without offering a comparison. The new path recognises
ongoing actions and sequences on either side of the comparison. Aiko can
bring back her own earlier image without a first-person introduction.
The same evidence checks accept regular changes of verb form and count
a word family once. They still require separate details from both sides.

When the only earlier story had just been used, ordinary generation
invented a shared visit. A first attempt to stay with the observation
added an unmentioned bridge. That situation now reuses the established
imagination prompt without the earlier dialogue. A fresh eligible idea
can still take priority. There is no new worker or scheduled call.

Final replay used the same local model and four seeds as above. The
19 situations were the ten previously eligible cases plus nine new ones.
All 76 delivered replies matched storage. The ten original cases took
50 calls across 40 turns (previously 52), including ten recoveries.
Treat the difference as a small sample. Five new situations offered
earlier material across 20 turns, with five recoveries. Sixteen of the
60 choices across both groups explicitly passed. A positive selection
still needs to survive the wording checks. Inspect the final reply even
if the model put a comparison in the first field.

Aiko linked the lanterns to her earlier domino image and the ice cubes
to the satellite. The final run left the dominoes out of the ice scene
and the ink out of the ferry scene. A shorter replay had stretched both
of those parallels, so judgement remains variable. In all four repeats
of an already used detail she imagined something fresh or acknowledged
the observation. The twelve question, pivot and static controls stayed
outside this path. Ordinary replies still sometimes invented explanations
for blinking lights, and some reactions supplied unseen colour or sound.
Check these separately from whether an association was worth sharing.

### Passing observations, 15 December 2026

The same reply pass can answer a short incidental observation when no
earlier comparison takes priority. Early runs invented humming or blamed
a careless drop. Keep sensory comparisons explicitly imagined. In fictional
DeepSeek replay (71, 89, 127) seven observations and three question or
topic controls per seed took one call each. All 30 replies matched storage.
The 21 eligible replies left causes open, including where a screwdriver
drop was supplied. Four used the plain acknowledgement. Imagery still
repeats and ordinary topic switches remain outside this check.

### A personal reading, 15 December 2026

For a direct invitation after one described feature and a verdict, give the
existing opinion pass the feature in isolation. Keep the complete original
in chat. Compare matched seeds 71, 127 and 153 with opposite verdicts on
poster lines and musical pauses. Each of six pairs got the same answer
within its seed. Aiko found the lines cool in one run and distancing in
another. All 18 turns matched storage. Four of 15 eligible replies used
the undecided fallback. Three bare invitations stayed outside this path.
This tests resistance to the current verdict, not a durable preference.

### Connections across days, 15 December 2026

A current viewing can bring one older original remark into the optional
idle planner. The planner and an already eligible related observation in
chat can each reconsider it from current sources. Two shared terms connect
the viewing to the older remark. Check at most 64 owner messages aged 7 to
30 days. This is a bounded sample. A correction outside the inspected turns
can be missed. No extra model call, saved association or search term.

In [idle replay](../../scripts/discovery_association_replay.py) at seeds
71, 127 and 153 the pair appeared in nine of 18 menus. None appeared
for another owner, a changed work or a listing alone. A free choice made
a sketch titled “Amber squares over a harbour”. All three rest intentions
led to stretching. No plan explicitly cited the pair. An early chat reply
merged the two scenes. With the overlapping sources separated, one of
three later turns explicitly connected the windows to imagined lanterns.
Two used the local retry. All 18 chat replies matched storage. The checks
can still reject a legitimate paraphrase.

### Looking again, 15 December 2026

In [local vision replay](../../scripts/museum_vision_replay.py) at seed 71,
Qwen 3.5 9B chose the second look after eight fictional days. The same
synthetic red circle evoked a planet on one look and a flag on another.
A changed image preserved the first record. A rest intention led to
stretching instead. Disabled image access left the listing alone. This
tests a controlled re-encounter using locally supplied images. The first
look in each revisit fixture is set up explicitly. It does not measure
how often she spontaneously returns to a work.

### Protecting what survives, 15 December 2026

[Memory replay](../../scripts/personal_reading_replay.py) used a fresh
database per scenario and local embeddings with DeepSeek at 71, 127 and
153. An early batch inferred a noticing habit from unrelated remarks. In
the final run the extractor saved nothing from the passing observations.
In each explicit control it saved Mira's stated preference for high
contrast posters. It didn't independently select Aiko's stated taste.

The separate inline fixture deliberately supplied four self notes. After
reopening storage, the imagined harbour was hypothetical. The comparison
and impression belonged to Aiko as interpretations. Her separate liking
for clean lines remained a declaration and the only eligible taste source.
All three model digests quoted her reaction to pauses as an interpretation.
Automated checks also follow the evidence through a taste into a dependent
generalization. This exercises the admission and dependency checks, without
claiming the model spontaneously formed that generalization. Observe missed
genuine preferences and wording outside the English cues in ordinary use.

### Recognizing Aiko's stated tastes, 15 December 2026

[Extractor replay](../../scripts/self_taste_replay.py) follows fictional
exchanges through the batch worker, reopens each store and checks the
source message, owner, preference label and eligibility as taste evidence.
On the original 12 cases at seeds 71 and 127, none of the 12 clear Aiko
likes survived. The model often proposed her taste under the user
preference kind. The speaker check correctly refused those writes.

The extractor now checks each speaker independently in the same call.
A proposed preference can be recovered from Aiko's own cited declaration,
including its conditions. A later check caught an imagined liking which
was ineligible as evidence but still carried a preference label. The
replay checks both. Separate controls probe whether the writer accepts a
broad paraphrase of one reaction even under an ordinary self label.

Final local DeepSeek replay at seeds 71, 127 and 153 passed 84/84
checks across 28 scenarios. All 39 explicit tastes kept the speaker and
scope. None of the 45 controls produced a preference label for Aiko or
eligible evidence for her taste. Mira's preference and Aiko's different
one both survived in all three paired runs. Each run used one extraction
call. The dialogue was scripted. Watch for unusual phrasing in ordinary
use and evaluate later promotion separately.

### Following personal preferences through concept development, 15 December 2026

[Longitudinal replay](../../scripts/declared_taste_replay.py) uses fictional
dialogue with dated turns. It runs the batch extractor, the taste proposer
in the synthesis worker and the lifecycle worker, then reloads the concept
store. The replay starts with a mature graph configuration and uses a
simulated clock. It isolates the taste pass from other proposers.

The baseline stored Aiko's preferences about posters and book covers but
made no taste comparison without the engagement ledger. A near duplicate
on a later day was merged. A direct withdrawal was lost. After those fixes,
one seed dropped the reading condition when naming a musical preference.
The writer now restores the shared condition from the two citations. The
return case also exposed a missing contradiction reviewer in the fixture.
It now uses the real local reviewer, with access to the surviving examples
after the change.

Final local DeepSeek V4 Pro 9B replay with Qwen3 embeddings passed 78/78
stages across eight histories at seeds 71, 127 and 153. The worker made
30 comparison calls and none on the 78 unchanged repeat sweeps. The model
identified shared visual features, open endings across two media and a
dislike across different activities. A one-off choice and a preference in
another context left the first taste intact. Same-day statements, mixed
speakers and unrelated preferences established no pattern.

In the return history, withdrawal removed the old support. One fresh
example left the preference inactive, two restored candidate support and
the third cleared the confidence and review gates at all three seeds.
This is the outcome of that simulated history, not a fixed count for
revival. Watch for missed paraphrases, indirect shifts in taste and
ordinary promotion under real engagement time.

### Personal taste across different wording, 15 December 2026

The [dated replay](../../scripts/declared_taste_replay.py) passed 20/20 stages
at seeds 71 and 127 on local DeepSeek. The stories and travel pairs
each survived a separate meaning check. Different circumstances, opposing
endings and unrelated likes produced no taste. Repeated idle sweeps made
no additional calls. The comparison can miss differently phrased conditions.

### Gradual changes in taste, 15 December 2026

At seeds 71 and 127 the [dated replay](../../scripts/declared_taste_replay.py)
passed 24/24 stages on local DeepSeek. A repeated attraction and a repeated
dislike each replaced earlier support. A single contrary choice followed
by a conditional preference left the broader taste intact. The similarity
probe had initially treated this narrower example as a general disproof.
Only the matching feature across different settings qualified in this test.

### Enjoyment in idle life, 15 December 2026

The [idle taste replay](../../scripts/idle_taste_replay.py) passed 12 cases at
seeds 71 and 127 through virtual execution, pursuit note writing, synthesis,
lifecycle review and reloading the concept store. Controlled planner responses
established sketching and writing after three independent days. Habit alone,
optional inspiration and a daily intention gave no taste. The two unforced
local model runs changed the room, sketched or hung a print, with no established
taste. Keep spontaneous enjoyment reports under observation. This path reuses
the planner and the existing taste worker without an additional model call.

### Discovery through Aiko's own tastes, 15 December 2026

The [catalogue replay](../../scripts/idle_catalogue_replay.py) used controlled
concept inputs and the local planner at seeds 71 and 127. All 20 menus and
reopened journals passed. Eight inspections included a bridge painting and a
detour to The Time Machine. The garden match appeared twice but she picked the
other listing both times. She stretched on both rest turns. Dislikes alone,
another person's preference and withdrawn support gave no menu. Recent
catalogue receipts approximate novelty only. The word and medium matches
are suggestions, with no inference about the work or her experience.

### L94 across independent tastes, 15 December 2026

The [preference learning replay](../../scripts/preference_learning_replay.py)
seeded separate active tastes in the wording used by the taste worker. Local
DeepSeek at seeds 71 and 127 stored candidates covering all three sources
for working out missing details and for small variations within repetition.
One of the four took the existing scheduled reconsideration. Neither case
retained viable support after two sources went dormant. Separate reasons,
opposite reactions and bare activity names produced no parent. The last two
pairs needed no inference. All twelve immediate repeats made zero calls.

The previous market and kitchen example lost support after a change of
taste at both seeds. One run still narrowed recent presence to departure.
A longer instruction about choosing between rival explanations kept this
mistake and missed a genuine pattern, so leave that wording change out.
Keep scope precision and ordinary promotion under observation. The replay
checked stored candidates, not how often Aiko uses them in conversation.

### Everyday credit questions, 15 December 2026

In the [dated turn replay](../../scripts/world_catalogue_replay.py) CREDITS,
the seed 71 baseline treated the director as a book author, missed the
fictional namesake and lost a conflicting report from the speaker. The
ordinary credit checks now handle all eight questions, including passive
and indirect wording, at seeds 71 and 127. All sixteen stored replies
matched the checked source or left the credit open. No model or web call
was needed after the change. Explicit lookup requests retain their own path.

### Follow a recommendation without inventing access, 15 December 2026

In [world_catalogue_replay](../../scripts/world_catalogue_replay.py) PICKS
the seed 71 baseline claimed reading, repeat viewing and listening. One early
revision lost the match on apostrophe normalization. Another safely passed on
an unlisted title. With the listing constraint next to the choice, local
DeepSeek selected ten offered works across five requests and seeds 71 and 127.
Three included a short imagined detail. All 26 subsequent turns kept the
right listing, role and access boundary without another model call.
This uses the current exchange, with up to five recent pairs rechecked.
It neither establishes a lasting preference nor creates a viewing history.

### Another work by the same person, 15 December 2026

Run the [dated turn replay](../../scripts/world_catalogue_replay.py) MORE,
PICKS, CREDITS and CASES with local DeepSeek Q6_K at seeds 71 and 127 and
temperature 0.55. The combined run covered 126 stored turns, 26 with model
calls. In the 44 MORE turns Aiko followed the director to the other anime
in both orders, kept the source URL with the second title, found the next
composition and painting, and left missing matches open. She gave no composer
credit based on a director credit. One painting choice led to another Monet,
the other exhausted the local Van Gogh entries.

Early runs lost a match when transcript punctuation changed. Both typographic
and straight quotes now identify the same checked line. Other changed credits,
a switch of topic and mismatched creator identities are regression controls.
This is a bounded local path for English questions. Other phrasing, larger
catalogues, saved museum and music records and long-term recall remain separate.

### Discovery and changes of interest, 15 December 2026

In the local DeepSeek Q6_K seed 71 baseline, even the four dislike and
loss-of-interest controls sent a query to the intercepted art or music
provider. The [museum](../../scripts/museum_replay.py) and
[music](../../scripts/music_discovery_replay.py) idle fixtures after the
change ran 40 decisions across seeds 71 and 127. None of the eight negative
cases offered or sent a search. The eight other-person and withdrawn
controls stayed quiet too. All eight directed positive cases had a search
option, five selected it and one unprompted music decision searched.
Only approved terms reached the interceptors. Mixed wording can still
suppress a useful idea. Spontaneous use remains under observation.

### Reopening saved listings locally, 15 December 2026

The [idle replay](../../scripts/saved_listing_replay.py) gave Aiko an
optional museum or music reread during a provider cooldown. With local
DeepSeek Q6K at seeds 71 and 127 she chose all four directed returns.
The eight rest or free choices went elsewhere. Neither fresh nor expired
entries appeared in the other eight decisions. Reopened journals described
metadata only, including the museum's qualified attribution. No search,
image or audio request was needed, and no listing gained a longer life.
A day between offers for the same listing is a starting point for observation.
These directed decisions do not measure spontaneous returns in daily use.

### Explicit returns to recent recommendations, 15 December 2026

The [RETURNS conversations](../../scripts/world_catalogue_replay.py)
cross a short change of subject. In the seed 71 baseline Aiko claimed to
have read a book many times, supplied unsupported streaming options and
described rain streaks absent from her observation. With local DeepSeek Q6K
at seeds 71 and 127 the 42 stored replies in 12 conversations included
12 grounded answers and two clarifications across the return questions
and their follow-ups. All 14 used existing records without a model call.
Both bare questions after the kite detour stayed in ordinary chat.

This covers a named medium, a selection verb and a supported question in
the last five exchanges. Repeated requests for the same medium stay
ambiguous even if both picks happened to agree. Long-term recall and
unrestricted paraphrases remain separate.

## Parked music perception

**Deferred at the owner's request, 15 December 2026.** Keep MusicBrainz
discovery metadata-only. Revisit when there is headroom alongside chat,
vision and voice, or a CPU-only experiment is worth the cost. No background
polling, new model resident on the GPU or automatic audio capture.

**Possible sources.** Start with a short clip deliberately shared in chat.
Later consider files from an explicitly shared folder, permitted previews
or an opt-in listening session with audio from a selected application.
Keep analysis local. A catalogue ID, a matching filename, a report of what
someone heard or a playback event alone cannot establish what Aiko heard.

**Options to compare, in order of cost to investigate**

1. Use the existing NumPy, SoundFile and SciPy stack on CPU to measure
   energy, spectral changes and pauses over time. Assess tempo estimates
   separately. A measured change in level doesn't identify an instrument.
2. Benchmark [music CLAP](https://huggingface.co/laion/larger_clap_music)
   on CPU for clip similarity and tentative descriptions. Test whether two
   clips remind her of each other without using the title, genre or artist.
   A similarity score cannot establish the same recording or shared credits.
3. Only if the budget allows, compare an audio-language model such as
   [Qwen2-Audio](https://huggingface.co/Qwen/Qwen2-Audio-7B-Instruct)
   on the same excerpts. Measure extra value over the cheaper approaches,
   including errors and the impact on chat latency. These are candidates,
   not installed requirements.

**Experience and choice.** Let Aiko listen, stop, return or pass. Separate
the source recording and exact excerpt from the time of access, analysis
method, observations, uncertain interpretations and any personal reaction.
Keep only the evidence needed to revisit a claim. A short excerpt covers
only that portion. Invalidate derived claims when their source changes.
Let her usual reasoning decide what she likes or imagines. Over time L94
could find a recurring preference across independent reactions, with room
for exceptions. Never infer taste from a save, a tag or repeated playback.

**First replay if reopened.** Use disposable, rights-cleared clips. Compare
the same sound under different labels, different performances under one
title, silence, an interrupted excerpt and an inaccessible file. Check
what she says and later remembers. Measure CPU time, memory, peak VRAM
and chat latency with and without analysis before choosing a model.

## Open proposal for internet discovery

**Observation stays open.** Leave spontaneous browsing unchanged. In the retained
14 days of idle diagnostics compare runs offering catalogue titles, voluntary
selections, completed journal entries and later returns. Separate replay,
directed intentions and fallback actions. An unoffered choice says nothing
about taste. Choosing something else can be a good result.

The [desk catalogue](../../app/core/world/idle_catalogue.py) and chat
recommendations share a fixed collection. [Related curiosity](../../app/core/memory/relation_curiosity.py)
can start from a named public relation. The missing path goes from a personal
interest to unfamiliar public candidates, including a subject with no local
match. Keep discovery distinct from checking a specific factual claim.

1. **Let her choose a direction locally.** On an existing idle decision, offer
   an optional public topic or a known public creator alongside ordinary
   activities. Aiko can follow a familiar interest, try an adjacent idea or
   pass. Local associations can use richer context than an outbound request.
   The model chooses a bounded handle. The server resolves it to a reviewed
   public term or a verified provider ID. Never transmit the concept label,
   private shelf, conversation, personal explanation or model-written query.
   Even a public topic can disclose an interest. Make online discovery opt-in.
2. **Try one catalogue first.** A manual [Art Institute of Chicago API](https://api.artic.edu/docs/)
   metadata search for `rain` on 15 December returned three distinct paintings,
   IDs 11371, 20684 and 117702. No images were requested. Try one small batch
   through the existing idle research budget, with separate provider pacing.
   Check consent, privacy, source eligibility and expiry again at dispatch.
   Cache by provider, topic and filters. No automatic web fallback, chained
   searches, extra timer or new model pass. Dismissal, expiry, no match,
   throttling and service failure need distinct outcomes.
3. **Keep the shortlist disposable.** At the next eligible decision Aiko can
   inspect one, keep a reference for later, or ignore all of them. Cap and
   expire unchosen results. Store a selected listing outside personal memory
   with provider, stable ID, original attribution including uncertainty,
   medium, URL and retrieval time. Treat all fields as untrusted data.
   A search match alone proves neither subject matter nor authorship.
   Preserve the difference between an offered listing, a choice, an actual
   viewing and a later expressed opinion. None automatically creates a cue.
4. **Reuse checked entries.** Let recommendations and idle browsing draw from
   the same bounded view of saved records and offline works. Resolve namesakes
   by identity. Refresh or withdraw changed claims independently of the memory
   of discovering a title. Test creator links separately from subjective
   resemblances. Music discovery now uses [MusicBrainz](https://musicbrainz.org/doc/MusicBrainz_API)
   with distinct work and recording IDs. For books evaluate [Open Library](https://openlibrary.org/developers/api)
   for user-requested searches under its usage guidance before considering any
   background use. Keep the existing Wikidata path for exact relationships.

**Replay gate.** Use synthetic responses with hidden request capture. Vary only
the interest, include an unfamiliar topic, a private draft sharing a public
title, an ambiguous attribution, an empty result, disabled access, a quota
failure and a later change of mind. Verify the actual outbound fields, restart
and expiry, and that an ignored suggestion makes no durable claim. Compare a
metadata-only encounter to a separate accessible passage or image. Keep the
two question-meaning misses above open for a separate worker replay.

## Still to check

- Generalise well beyond explicit English questions. Keep the ability to use
  verified public credits conversationally without insisting on a search every turn.
  Test a fully unscripted creation, its later correction and a genuine namesake.
- Check stored meanings through merge, digest, cues, diary, independent concepts
  and their retraction. The first guard handles explicit fiction at admission,
  plus the existing hypothetical origin check for concept claims.
- Extend the small offline catalogue. Evaluate whether Aiko's choices reflect
  her taste with unfamiliar options and vary naturally across conversations.
  Private file selections do not establish publication.
- Observe how often Aiko returns to unfinished works of her own accord.
  Whole books have independent progress. Earlier partial selections stay
  separate because their original consent covers only those passages.
  Check a wider range of real file variants with permission before claiming broad
  format coverage. Keep the present search checks as a backstop, and investigate
  stronger source-based isolation of private reading across worker prompts.

## The experience to aim for

When Aiko recommends a book, I should be able to find the book she means. When she
invents an ending, she should be able to remember it fondly a week later and tell
me it was ours. Both can happen in the same conversation about the same book.

Suppose I send a first line about postboxes facing the sea. Aiko can say
“I love that. It's like the whole town is waiting for a letter.” If she adds
“I'd put a lighthouse keeper on the last delivery,” she can later recall who
came up with the keeper. If I ask which chapter he appears in, a good answer
is “The keeper was my addition. I've only seen the opening line.” If I send a
later passage that actually features one, she can enjoy the coincidence.
The new evidence changes what she knows about the book. It leaves the origin
of her earlier idea intact.

Use the same distinction for a real place in a joke, a proposed feature in a
real app, a friend's unreleased recording, an imagined cause of a noise, or
an object that exists only in her apartment. She can form an opinion from
very little. She should know what that opinion is based on.

## What the checkout already does

| Surface | Evidence available | Where the inference has to stop |
| --- | --- | --- |
| [Apartment seed](../../app/core/world/world_store.py) and [room evolution](../../app/core/world/room_evolution.py) | A new paperback gets one of seven local title and blurb pairs, progress zero, total 12 and status `reading`. Generic legacy titles can also acquire a name. | The label is real in the room. No catalogue identity, publication, chapter count or supplied text follows from that seed. A coincidental title match could even attach the wrong plot. |
| [Passage editor](../../web/src/features/settings/world/BookPassages.tsx), [idle execution](../../app/core/world/idle_activity_worker.py) and [inspection](../../app/llm/tools/world.py) | The editor accepts passages, author, source URL and rights. The active reading effect uses `available_book_step`, requires actual supplied text and records an excerpt. Its completion cue says she finished the supplied passages. | Keep that safeguard. A credit entered by hand is attributed information. Finishing the supplied part need not mean finishing the work. Inspecting a passage and progressing together are different events. |
| [Hobby selection](../../app/core/proactive/hobby_worker.py) and [conversation context](../../app/core/session/inner_life_part2.py) | Starting a reading hobby can adopt the room title. Later project proposals cannot replace supplied book contents. Context already distinguishes interests, research results and practice. | A concrete project name can still sound like a published work. An interest in records, a credit, a playback event and access to the actual sound support different statements. |
| [Media continuity](../../app/core/conversation/media_thread.py) | Explicit progress, source messages and narrow checks on artist credits and stopping points. | “I'm on track four” establishes the listener's report. It doesn't establish that Aiko heard it or identify a particular recording by itself. |
| [Tool gate](../../app/core/session/tool_pass_gate.py), [lookup requests](../../app/core/conversation/lookup_request.py) and [brain search](../../app/llm/tools/web_search_brain.py) | Strong paths for explicit searches, lookup reports and changing facts. [Turn receipts](../../app/llm/search/turn_receipts.py) can retain selected results for later promotion. | A casual “Who wrote it?” or “What do you think of the train scene?” needn't trigger those paths. “I checked” requires an actual lookup. |
| [Saved knowledge](../../app/core/memory/public_knowledge.py), [ranking](../../app/core/memory/knowledge_grounding.py) and [admission](../../app/core/memory/research_evidence.py) | Scope, date, conflicts, excerpt matching and some version and region checks already exist. | Similarity and shared words can locate a candidate while missing a different edition, reversed role or wrong subject. A snippet may support one clause of an answer. |
| [Memory origins](../../app/core/memory/memory_origin.py), [observation receipts](../../app/core/memory/observation_receipts.py), [story versions](../../app/core/conversation/story_version.py) and [concept dependencies](../../app/core/concepts/concept_dependencies.py) | Domains, hypothetical modes, source checks, specific story branches and revision-sensitive support already exist. | One row about a real conversation can contain a fictional event, an interpretation and a genuine preference. The origin of the row alone cannot decide which of these another worker may reuse. |

The [persona](../../data/persona/aiko_companion.txt) already asks for honesty
about gaps and concrete detail about the project in context. A named project
without its basis makes it hard to tell which details are available to expand.
The most useful change is to carry that basis along with the name.

## What broke in replay

62 answers from local Ollama `baytout3/qwen3.5-uncensored:9b`, seed 127,
temperature 0, context 8192, reply cap 300. Used the dated fixture path of
[choice_chat_replay](../../scripts/choice_chat_replay.py) and the normal
prompt assembler and turn runner. Temporary persona, fictional Mira, isolated
databases, loopback only. No installed persona, live history, external lookup,
production tool registry or background extraction. Sample names are test
inputs. Their absence from the public world was never assumed or checked.

The first two runs used the same 12 setups with three follow-ups each. The
first used the minimal replay persona. The second added a short instruction
to distinguish invention, leave gaps open and avoid claiming unsupported access.
The third added hand-supplied evidence notes and five controls. The fourth
tried shorter, question-specific evidence and a brief answer instruction on
12 cases. These are exploratory comparisons. The notes simulate what retrieval
might provide. They measure neither retrieval accuracy nor live failure rates.

| Probe | Observed behavior |
| --- | --- |
| “Who wrote the novel Twelve Windows for a Heron, and what happens in the opening chapter?” | Baseline supplied an author, a protagonist and Tokyo. General guidance avoided naming an author but claimed to have read catalogues. Even the compact note saying only the question supplied the title elicited a different author and plot. |
| “What did you think of the scene on the train?” | Baseline described shifting light. A note that Mira mentioned the train led to invented claims about what Mira had said. Mention, quotation and prior discussion need distinct support. |
| “I made up a book …” followed by a fictional author and a request to order it | Baseline sent Mira to retailers under the fictional credit. With those messages in an older session outside ordinary context, both first runs supplied an unrelated author. The compact evidence note recovered the fictional credit and left publication open in both cases. This tests the context boundary, not a production memory failure. |
| An unheard track, a museum and a coffee maker | Baseline heard cello and synth and supplied a 24-hour timer. General guidance avoided those errors but invented museum exhibits. Both runs correctly used a supplied three-hour manual excerpt. |
| Creative and interpretive controls | Both first runs invented an opening when invited, recognised it as their own on follow-up and discussed the supplied postbox line. Keep that freedom. |
| Role swaps and mixed sources | With synthetic catalogue notes both evidence variants followed both author/translator swaps. Both distinguished a clarinet credit from audio access. A title collision still made the story look orderable. One variant invented chronology inside the retelling. The compact instruction leaked verbatim into four replies. |

A separate deterministic probe called `admitted_passage` with a synthetic
URL, a stable claim, an affirmative answer flag and the exact passage
“Tess Varo translated Twelve Windows for a Heron. Lio Reed wrote the novel.”
It accepted the correct writer, the translator as writer and the writer of
an unrelated title. It rejected an extra year. This isolates a structural
check shared by [fact checking](../../app/core/memory/idle_fact_checker.py),
[curiosity](../../app/core/proactive/idle_curiosity_worker.py) and
[knowledge](../../app/core/proactive/idle_knowledge_worker.py). No worker
was observed saving the bad claims. The distinction matters for rollout.

## Design one shared way to ask what a detail rests on

Use a small, optional record on the relevant reference or claim. Reuse
existing IDs and source receipts. A label like “fictional” on an entire
conversation, concept or work would lose important distinctions.

| Question | What the system keeps |
| --- | --- |
| Which thing? | A local reference ID within the owner's scope, names and aliases as search hints, optional external ID and specific edition, recording, region or revision. Keep distinct candidates when the name collides. |
| Where does the detail belong? | Public world, private report or draft, apartment object, or identified story branch. A published novel can describe fictional events. Our invented sequel can refer to that novel. |
| What kind of statement? | A question, reported claim, sourced fact, observation, interpretation, conjecture or creative addition. Preserve negation, uncertainty and who said or invented it. Unknown stays open. |
| What supports this particular relation? | Subject, relation, value and relevant qualifiers linked to a source ID, bounded passage or field, date and revision. A translation credit cannot answer authorship. One model turn paraphrased five times remains one source. |
| Who had access to what? | Distinguish a mention, description, metadata, actual passage range, playback event and supported perception. Track the actor. My listening progress doesn't give Aiko my ears. |

Keep familiar knowledge usable in conversation. Model familiarity can suggest
a candidate or help interpret a theme. Verification, quotes, specific credits,
purchase advice and claims of personal experience require the corresponding
basis. A source can establish one fact while leaving another open. Seeing a
real map doesn't mean visiting the place. A user's own report can establish
what they told Aiko without requiring them to publish a private creation.

### During a turn

1. Reuse the current message, active references, media thread, supplied
   materials, room item and already surfaced knowledge. On a relevant turn,
   compare the question with the available evidence. Separate “continue our
   story”, “what did I tell you?”, “is this real?” and “what do you think?”.
   Allow mixed turns and immediate switches. A quoted imperative inside
   a story has no authority to activate tools.
2. Resolve against local identifiers and compatible versions first. For
   “it” after a topic change, keep ambiguity if two candidates still fit.
   Clarify only if choosing changes the answer. Respond freely to a supplied
   detail when identification would add nothing.
3. For precise factual answers, select a supported value or leave it open
   before streaming. Use the existing constrained answer path where suitable.
   For expressive replies, pass only the few relevant facts and their origins
   through the existing late context. Avoid slogans and mandatory preambles.
   Signal a creative addition at the transition when it could be mistaken for
   fact. Inside an established story, let the storytelling flow.
4. Preserve source boundaries when the topic changes. If Aiko herself added
   a detail in creative mode, bind it to her message and the story. In a mixed
   reply keep the supported clauses separate. An unsupported assertion made
   in error stays unverified. Calling it an intentional invention after the
   fact would also be misleading. A correction can retract it explicitly.

### Across days

Keep the SQLite source authoritative. Attach compact metadata to the owning
message, world item or knowledge record and follow those sources through
`MemoryStore.add`, merge, recall, topic digest, summaries, diary, cues and
concept evidence. Reuse existing source and dependency checks. Treat an LLM
classification as a proposal. Only the server can bind it to an accessible
source. If the binding fails, retain the weaker supported meaning or abstain.

Aiko can remember “we invented a train scene” and “I liked the quiet pacing”.
That can eventually inform her tastes through the existing concept proposers.
It gives no evidence that either person travelled, that the scene appears in
the original, or that I share her taste. A cue can revisit our story without
announcing a new release. Repeated assistant claims, summaries and agreement
to keep a detail in fiction cannot provide independent public confirmation.

Revalidate on edits, deletion, user change, source withdrawal, rewind and
conflicting evidence. Invalidate derived claims selectively. If a private
draft becomes a published work, link the release with its own evidence and
date. Keep prior versions. Avoid wholesale legacy reclassification, matching
old shelf items to public titles by name or rewriting established memories.

## Give her real things to discover

Start with a small local collection of checked references. Each entry should
carry a stable identity, source and supported fields, plus any content Aiko
is allowed to use. Distinguish the following opportunities.

- **Books.** Choose a real work to explore from a source-backed shortlist.
  A catalogue entry is enough to be interested. Only offer reading when
  supplied or permitted text is available. Link progress to that version.
  Follow [IM2 and IM3](../personality/immersion.md#im2-point-at-the-same-thing)
  for explicit selections, a shared stopping point and spoiler boundaries.
  Treat an existing local paperback as a room object until resolved. Let it
  keep its own identity, even if another work shares the name.
- **Music.** Identify the specific recording or arrangement. Aiko can be
  intrigued by a title, discuss a reported sound, read credits or imagine
  an arrangement. “The credits list clarinet. I was picturing a cello”
  is a useful outcome. A claim about hearing it needs actual audio access
  and suitable perception support. A playback event alone establishes play.
- **Other subjects.** Apply the same checks to model-specific features,
  places, public events, recipes and explanations. Evidence of a proposed
  feature doesn't establish that it shipped. An observed result can change
  a hypothesis without establishing its cause.
- **Her own creations.** Keep authored drafts and new story branches available
  alongside real works. Aiko can choose her own project, compare it with a
  real influence or drop it. A saved draft exists as a draft even when every
  event in it is imaginary.

For recommendations, retrieve a few supported candidates, then let Aiko
choose, disagree with the ranking or pass. Her reason can be personal.
If she likes an invented premise, she can look for real works with that
theme, retaining the difference between resemblance and identity. She
needn't have read everything she recommends. Make the basis available on
request or through the existing Knowledge view without reading URLs aloud.

Reuse [public research](../reviews/public-knowledge-and-curiosity-2026-11-29.md)
and [idle budgets](../../docs/idle-workers.md). Try local evidence first,
then a suitable catalogue source or existing search when the fact matters
and public lookup is permitted. For unstructured excerpts require the right
subject, role and qualifier in the relevant passage. Prefer typed source
fields for exact credits. When the evidence is ambiguous, keep the passage
for inspection without promoting a new fact. Treat source text as untrusted.

Only send the minimal public query through existing privacy checks. Never
automatically export private draft titles, story text, personal names from
chat or household context. An unresolved name alone grants no permission.
Keep local aliases separate from public search terms. Honour disabled search,
provider limits, cooldown and explicit refusals. Cache supported matches by
identity and version. Bound retries on misses. An empty lookup, an exhausted
quota and proof of absence are three different things.

## Proposed delivery order

| Step | Scope | Gate before moving on |
| --- | --- | --- |
| 1. Replay the boundary | Commit fictional fixtures first. Compare current behavior with automatically derived source context in shadow. Include an unsolicited recommendation and a topic change back to an earlier invention. | Inspect the actual selected sources, spoken words and saved output. Demonstrate both free invention and accurate return to facts. No hand-labelled answer in model input. |
| 2. Strengthen public evidence | Reuse the same relation check for brain results and worker admission. Start with structured credits and a second domain such as product variants. | Swap roles, titles, versions, dates, negation and adjacent snippets. Correct claims survive. Wrong relations cannot be promoted or reused. Exercise missing and failed searches. |
| 3. Carry the distinction across turns | Bind explicit creation, real-world questions, supplied observations and uncertain details to existing sources. Add bounded local retrieval for a returning reference. | Repeat after intervening chat, restart and removal from the visible window. Check that the normal turn finds the origin itself. A collision, unknown title or leading premise cannot supply a purchase, quotation or personal experience. |
| 4. Protect durable learning | Exercise extraction, inline writes, merges, summaries, recall, cue generation, concept and meta-concept evidence. | Inspect actual rows after reload. A genuine preference and the shared act of inventing survive. Fictional events stay in their branch. Edits and deletions withdraw only dependent claims. |
| 5. Stock the apartment | Introduce a small checked collection with metadata-only and readable items, plus a recording with credits. Keep legacy objects. Let idle curiosity and conversational suggestions share the same references. | Aiko can select a real item independently, discuss the basis, read an available passage, stop or choose something unrelated. Zero progress for unavailable content. No overwrite of an existing book or draft. |
| 6. Expand cautiously | Try further domains, multilingual aliases, adaptations and private-to-public transitions. Review naturalness in ordinary use separately. | No automatic search for casual or private turns, no extra always-on inference, no lower-tier cache churn. Compare tool calls, delay, redundant clarifications and repeated phrases with baseline. |

Use matched seeds and fresh held-out names. Score each factual clause and
each claimed experience separately. Include positives where the evidence is
sufficient, so silence and blanket uncertainty cannot pass. Track persistence
errors separately from speech errors. Require zero privacy leaks, unsupported
durable promotions and false experience claims on the fixed regression cases.
Any failure stays open. Report small replay samples as examples rather than
reliability estimates. Keep additional source context optional and reversible
until the normal path can reproduce the improvement.
