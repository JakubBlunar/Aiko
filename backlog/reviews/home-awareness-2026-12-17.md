# Home awareness and personal significance

Run `python -m scripts.home_awareness_replay --model tranhuythang9999/deepseek-v4-pro-9b-heretic:q6k --seed 71`
with AIKO_REPLAY_GROUP set to the group under review. Fictional people,
disposable local stores, loopback Ollama with qwen3-embedding:0.6b for
embedding checks. These are replay checks only.

## 1. Attribution

In `attribution`, both reports kept the full condition. The second
proposal paraphrased a friend's preference. The stored fallback named Mira
as speaker and kept Lio as the person who liked diagrams. Regression
replays also cover the absent-name fallback and concept eligibility.

## 2. Layout

In `layout` the replacement prompt supplied the windowsill, split mode
supplied the reading corner and a poem request got only the local studio.
The first trial placed unassigned pots on the sill. Omitting supplies from
the compact view left the sill correctly clear. Final prompts ranged from
1,186 to 1,190 tokens in this small synthetic persona.

## 3. Dated discoveries

In `discovery` a kitchen visit was first recorded through a different
action, then the store was closed and reopened four days later. The first
trial invented a backstory on the unvisited control. After narrowing
date questions, seeds 71 and 127 gave November 22 in both visited cases
and left both unvisited dates open. This uses the fixture's original
notice even without a pursuit note or active conversation history.

## 4. Changes versus visits

The first overview exposed a pinboard inventory as if it were a change.
The comparison now replaces the local inventory on broad home questions.
Both seeds in `overview` distinguished all three conditions (fresh,
unvisited and reading corner visited). Installation and visit shared a
date here. One answer called it the addition date. The date-only trial
above exercises the question about noticing. The runner now explicitly
seeds both stream and tool calls. Reran layout at 71 and discovery at
71 and 127 after verifying the seed path.

## 5. Optional exploration

In `explore` both seeds chose look_around for an invitation to inspect.
For a less specific hint 71 inspected and 127 asked instead. Neither
moved when asked to stay or used room tools for a question about a poem.
A first trial confused a seed inventory with carrying an object. Another
produced a spurious second tool call in prose. The final replies used
a smaller comparison after inspection and showed neither failure. One
called individual studio fixtures new even though the change evidence is
area-level. The model still has latitude in how it describes the room.

## 6. Personal significance

In `connect` nine fictional turns at seeds 71 and 127 used an empty vector
index to isolate the bounded memory path. It supplied the original speaker
and words on a visited room, a gift, an editor capability, a stated aim
and two promise cases. No extra connection on an unseen room, another
recipient or a pivot. No new memory was written. Earlier runs reversed
the speaker and assumed a giver remembered a wish. With the revised
attribution, both gift replies appreciated the color. Both left the maker
open on ambiguous news and acknowledged explicit completion. Aiko related
the sill to growing herbs, and sometimes just welcomed the field recording
shortcut without mentioning the earlier intention.

This supplies an opportunity, not a guarantee of speech accuracy. A reply
invented a planter and one extended an interest into an enduring taste.
A changed topic can still get a comment from the latest message itself.
The test isolates selection, so it doesn't measure competition in a dense
index. Focused checks covered 200 tests and 45 subtests, including receipt
edits, owner boundaries and preservation of the prefetched hit.

## 7. Evidence for physical details in shared moments

In `moments` both seeds saved the renovation surprise, retained an
explicitly reported gate placement, saved nothing when a vague question
was followed by an unsupported observation, and kept a first duet.
The initial stricter check lost the surprise when its purpose was
paraphrased. One final run recovered Mira's direct statement including
her reason. The other retained just the surprise. No gate or light
claim survived in either apartment memory. Checked saved SQLite rows,
not only the raw model proposals.

The 56 focused tests include dropped-clause timestamps and receipts,
questions, qualifications, spatial direction, explicit imagination and
inline tags. The scene filter is a conservative English heuristic. It
can miss novel descriptions and decline valid paraphrases. It does not
rewrite earlier memories or prevent the speaking model from improvising.

## Combined validation

The final matrix covers 27 fictional scenarios. Attribution (2) and layout
(3) ran at seed 71. Discovery (2), overview (3), exploration (4), connection
(9) and moments (4) ran at 71 and 127. That is 49 trials including repeated
scenarios. Both moment runs finished all four detector calls. Per seed three
saved a memory and one saved nothing. Trial counts describe exercise of the
paths, not a model accuracy score.

The affected selection reaches common chat and retrieval modules. A focused
cross-feature run covering both writers, context selection, grounding, home
state, tool decisions, conversation turns and shared moments passed 1,241
tests and 426 subtests with a Starlette deprecation warning. Python lint,
web type checking and documentation links passed. No live data was used
for replay. Useful follow-up observations include cases without overlapping
vocabulary, competition from other memories, and whether Aiko attributes
physical details correctly in spontaneous conversation.

## Paraphrased news

Run `python -m scripts.personal_connection_replay` with the same model
and seeds 71 and 127. Use AIKO_REPLAY_GROUP=paraphrase for six calibration
pairs and fresh for three held-out pairs. The optional marker and the
original quote reached the assembled turn on 4/6 and 3/3 positives per
seed. No markers on the nine nearby negatives at either seed. The alarm
control followed a discussion of night photos. Repeated seeds check reply
variation rather than adding new retrieval examples. These runs used the
empty index to isolate the new candidate. The original nine connection
cases passed at 71 too.

The conservative floor misses translating a sign with a phone and four-hand
music. A lower floor would also let in birdseed for a photography wish.
One answer mentioned duets even without the marker, so a plausible reply
alone cannot establish retrieval. Replies sometimes extended an interest
into a long wait or an intention to improve. The message indexer can share
the exact message embedding. A cold mixed-history turn may need one extra
embedding. No model is asked to decide whether to share a connection.

## Competition between memories

In the same runner, AIKO_REPLAY_GROUP=competition populated the vector
index with four verified statements per case, including a nearby rival.
Originally a generic gift of colored pencils highlighted the last drawing
interest saved. With tie handling, all five selection checks passed at
both seeds. An explicit reference to birds favored the bird drawing
preference, and exporting a recording favored the audio wish. Both orders
of the general pencil gift left birds and boats available through normal
retrieval without special emphasis. A topic change got no extra marker.
Seed 127 spontaneously picked birds in both ties. On the specific gift,
it overstated liking an activity as a habit the giver remembered.

## Personal reactions to a resemblance

With the same local setup, reactions (six situations) and fresh-reactions
(four additional situations) supplied one original statement each at seeds
71 and 127. All 20 turns included the expected source. An early instruction
about thanking the giver sometimes elicited that very assumption. The
revised guidance separates the speaker's interest from the giver's intent.
In the pencil and clay pairs the replies left an unstated motive open.
Both explicit clay explanations got an acknowledgement of remembering.
Some replies simply welcomed the idea, others imagined something specific.

**Open for observation.** The final rerun at 71 reproduced all selection
results across paraphrase, fresh, competition and the original connect
group. In the populated index the specific drawing gift still elicited
credit for remembering without evidence. Aiko also sometimes speaks as
if she can feel the clay, adds a reason for a changed layout, or uses
generic language about the crane guide. Identical selection does not
guarantee identical attribution across contexts. Test these separately
before extending the reply guidance further. No reply is rewritten and
these checks do not validate downstream memory collection.
