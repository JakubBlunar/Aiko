# The cue pool

A **cue** is not a memory. It is a conversational move Aiko is holding
but has not made yet: a topic that has gone quiet she might reopen, a
gap she noticed in what she knows, an association she wants to follow,
a question about the user's life she has been sitting on.

Seven workers produce these, and three more cues are chosen when their
block renders. Until schema v29 each of them kept its own bookkeeping in
one of three mutually incompatible shapes — a `kv_meta` JSON ring plus a
`surfaced_keys` set, a ring plus a watermark plus an in-memory slot, or
rows in the `memories` table — and none of those could answer the two
questions that decide whether any of it works.

**How much stock do I have?** A ring says what is newest, not what is
unspent. A worker could not stay dormant while cues were already
waiting, so every one of them leaned on a hand-picked daily cap to stop
itself instead: two a day here, three there, none with any evidence
behind them.

**Was it used?** The watermark advanced the moment a provider rendered
the block. A cue Aiko ignored was retired exactly like one she acted
on, which made the whole ring a write-only log of good intentions.

The pool is one table that answers both.

The [exploratory quality contract](hypothesis-cue-quality.md) also checks why a
generated suggestion is worth raising, preserves its direction through wants
and delivery, and distinguishes research opportunities from personal scenes.
Relevance chooses among eligible moves; it does not override source validity.

## The table

`cue_pool` (schema v29, created in
[`chat_database.py`](../app/core/infra/chat_database.py); wrapped by
[`CueStore`](../app/core/proactive/cue_store.py)).

The columns that carry the design:

| Column | Why it exists |
| --- | --- |
| `subject` | The cue's identity, normalised. Supersession keys on it and consumption matches against it. |
| `text` | The rendered cue line, written at production time so providers never re-render. |
| `state` | See below. |
| `surfaced_count` | Turns the cue sat in the prompt and Aiko did not raise it. |
| `ask_count` | Times she raised it and no answer came. |
| `not_before` | Re-ask cooldown; a released cue is invisible until it passes. |
| `used_evidence` | How the match was made (`lexical:0.67`), or why the cue died (`max_surfacings/...`). |
| `embedding` | The subject's vector, computed at write time so consumption never pays for an embed mid-turn. |

### States

```
pending ──▶ surfaced ──▶ used
                │  └────▶ awaiting ──▶ used
                └──────▶ pending (retry)
   any ────────────────▶ expired | superseded
```

`awaiting` exists because for some cue types Aiko saying the thing is
not the end of it: if she asks about X and the user answers about Y,
she asked and got nothing, the curiosity is not satisfied, and the cue
has to survive. See `fulfilment` below.

Terminal rows are **kept, not deleted**. "She was offered this four
times and never took it" is the satisfaction evidence, and it only
exists if the losers stay on the table.

### Two counters, not one

`surfaced_count` and `ask_count` bound different failure modes — the
model ignoring the cue versus the user not biting — and collapsing them
into one counter would make both invisible. Either exhausting sends the
cue to `expired`, which is what makes the retry loop safe even when the
matcher is wrong every single time.

## Policy

Everything type-specific lives in `CuePolicy` /`CUE_POLICIES` in
[`cue_accounting.py`](../app/core/proactive/cue_accounting.py). The
defaults are conservative at every field; a type that wants more says
so.

| Field | Meaning |
| --- | --- |
| `inventory_target` | How many pending cues counts as stocked. This is what replaced the daily caps. `0` means nothing stocks the type — see the surface-time ledger below. |
| `ttl_hours` | How long the cue stays worth saying. A dormant topic keeps for weeks; "did the espresso machine arrive" does not. |
| `max_surfacings` / `max_asks` | The two retry budgets. |
| `reask_cooldown_hours` | How long an unanswered question waits before she may ask again. |
| `surface_cooldown_hours` | How long after *any* cue of this type reached the prompt before a **new** one may. `0` (the default) means the shelf alone decides. |
| `fulfilment` | `spoken` (she said it), `answered` (she said it *and* the user engaged), `either_party` (the conversation landed on the subject, no matter who steered it there). |
| `match_mode` | `lexical` or `lexical_or_cosine`. |
| `match_scope` | Match her reply, or the whole turn. |
| `pick_order` | Which waiting cue to reach for first among those with the same number of chances. `newest` (the default) because a cue is built from context and the freshest framing still fits; `oldest` only for `tease_ledger`, where the wait *is* the content. **Since H43 this is the tie-break rather than the rule** — see "Choosing among the matches" below. |
| `handling_section` / `block` | The persona header hoisted into T6 alongside this cue, and the prompt block whose presence triggers it — see below. |

The `match_mode` split is the non-obvious one. **A cue whose subject is
on-topic by construction cannot use cosine.** `knowledge_gap_notice`
says "I keep circling X and never dug into it", where X *is* what you
are talking about, so a high cosine between her reply and X measures
"she stayed on topic" rather than "she used the cue". The off-topic
types (`associative_wander` matched against the distant half of its
pair, `dormant_interest`, `curiosity_gradient`) have the opposite
property: a high cosine there means she actually pivoted, which is
exactly the event.

### One type is both topic-gated and gap-armed

Every cue type reaches the prompt one of two ways: a provider matches it
against the live message, or a gap slot arms it out of a silence.
`concept_hypothesis` (L30b) is the only one that does both, and it needs
to. The natural moment to put an untested hunch to someone is while the
subject is already up, which no gap slot can detect; but a lull is a real
opening too, and holding out for topical luck would leave hunches queued
indefinitely.

Its provider tries the topic path first and only falls through to the gap
path if that found nothing. Two consequences worth knowing before copying
the shape:

- **The topic path does not set `_gap_cue_surfaced`**, matching
  `knowledge_gap_notice`. Riding a subject the user raised is not the same
  as opening out of silence, so the other gap cues on that turn stay free.
- **Its `CueSpec` is slot-less while still `gap_cue=True`**, so
  `armed_cues` counts pool stock rather than the pending slot. Most
  firings come from the topic path where no slot is involved, and
  slot-based arming would under-count those opportunities badly enough to
  make a working worker look broken in the ledger. The cost is that a rare
  gap-path loss can be misattributed under `lost_priority`.

The cosine is computed even for lexical-only types and recorded in
`used_evidence` on every verdict. That is the calibration data — once
a few hundred accumulate, comparing the distribution on turns where
lexical fired against turns where it did not says where the real floor
belongs, and the conservative types can be promoted on evidence rather
than on a guess.

### Scarcity is a surfacing property, not a production one

`surface_cooldown_hours` exists because deficit-driven production broke
something that used to work by accident. A few cue types are rare *by
nature* rather than because material is short — `self_callback` is one
per ten days or so, and always was. But that pacing lived in the
producer: a worker gated on a ten-day `last_fired_at` drafted one cue a
fortnight, and one drafted is one surfaced. Move the same worker onto an
inventory target and the shelf fills, and a full shelf empties itself
over consecutive turns.

The fix is to state the rarity where it belongs. A producer cooldown was
throttling the wrong thing anyway: it meant that when the shelf ran dry
the cue simply did not exist for ten days, so a perfect moment inside
the window found nothing to say. The cadence gate keeps the stock and
paces the *saying*.

It gates **first claims only**. A row that has already surfaced is
unfinished business — Aiko was shown it and did not take it — and the
retry is the whole point of holding it. `pick_pool_cue` implements this
as a filter over candidates rather than a check on the winner, because
`pending()` sorts unseen cues first: rejecting the row it returns would
hide a legitimate retry sitting directly behind a fresh cue that is
merely early. The clock is `CueStore.last_surfaced_at()`, the newest
`last_surfaced_at` for the type across *all* states — a cue she used is
the strongest possible reason not to open another.

**The hold is also why a decline reason cannot be inferred afterwards.**
It removes most of the shelf *before* the provider's predicate runs, so
"the predicate rejected something" and "this type is cadence-blocked" are
both true on the same turn, and `take_pool_cue` used to resolve that in
favour of `topic_miss`. Those two labels sit on opposite sides of the
reach denominator (`topic_miss` is eligible, `cadence_block` is not), so
the guess could only ever inflate it — for the largest bucket in the
ledger. `pick_pool_cue` now returns a `CuePick` carrying `considered`,
`held_for_cadence` and `rejected`, and `topic_miss` is recorded only when
the predicate was the sole refuser (H43).

## Choosing among the matches

The provider's topic predicate is an **admission** test, not a ranking.
As shipped it was far looser than it looked: `topic_relevant` accepted
**33.2% of every real (subject, message) pair**, so on a normal shelf
several cues "matched" every turn. `pick_pool_cue` returned the first of
them in `pending()` order — surfacings, then `pick_order` — which is a
criterion with no relationship to what the user just said. Combined, that
is how a cue got surfaced on a shared `and`: verdicts decided by word
overlap sit at cosine **0.370** against a measured null of **0.369**.

H43 fixed the *choice* and left admission alone, to protect reach. H47
measured the reach being protected and found it was not scarce — of 652
expired cues only 48 had never been shown, while **604 had been rendered
in front of her 1.4–2.0 times each and passed over** — so the stoplist is
now on at admission too. Both mechanisms are live: the stoplist decides
what may be considered, the cosine decides which of those she is handed.

So the cue's stored `embedding` is compared against the live message and
used to **order the admitted set**, with the highest cosine winning.
Three properties are load-bearing:

- **Admission is untouched, so reach cannot fall.** Only *which* accepted
  cue she is handed changes — on 49% of `concept_hypothesis` and
  `curiosity_gradient` turns, measured.
- **It degrades to the old behaviour.** No embedder, memory off, or a
  message too short to embed means every cosine is `None`, and `max`
  returns the first maximal element — the shelf's own order.
- **Ranking never reaches past the predicate.** A closer cue the provider
  refused does not win on cosine alone; that is the separate additive arm
  below, which is what `cue_topic_min_cosine` controls.

`cue_topic_min_cosine` (default `0.55`, sited on the measured null rather
than picked) admits a cue the word test refused when its subject is close
enough anyway — the same-subject-in-different-words case word overlap
structurally cannot see. Negative disables the arm and leaves ranking on.
Run [`scripts/topic_gate_report.py`](../scripts/topic_gate_report.py)
before changing it; it prints the null distribution first, because a
similarity threshold means nothing until you know the score between pairs
known to be unrelated.

### The stoplist at admission (H47)

`cue_topic_stoplist` (default `true`) drops function words from the
lexical arm, so a cue can no longer be admitted on a shared `and`, `the`
or `aiko`. Admission falls from **32.3% to 3.6% of pairs**, and what it
drops sits at a median cosine of **0.378 against a null median of
0.384** — very slightly *less* related than two texts drawn at random,
with only 3.3% above the null's p95.

The names carry more of this than their two entries suggest: cue subjects
are written *about* the two of them ("jacob's technical projects"), and he
addresses her by name constantly, which made `aiko` the fourth-largest
false-match carrier at 580 hits. They are not hardcoded — `GateOptions`
carries them from `assistant.name` and `assistant.user_name` via
`CuePoolMixin._topic_gate_options`, because only a caller holding settings
can know them. A provider that passes no options gets the stoplist with no
names, which costs precision and never correctness.

**If she goes too quiet, relax `cue_topic_min_cosine` to `0.50` before
turning the stoplist off.** That widens the semantic arm (7.3% of
unrelated pairs clear 0.50, against 1.8% at 0.55) instead of readmitting
function-word noise wholesale; `0.45` admits 20.2% and is not worth
having. `cue_topic_stoplist=false` reproduces the pre-H47 gate exactly and
is the A/B.

The number to watch is not the expiry rate but **expired rows split by
`surfaced_count`**: this change is meant to move "shown and passed over"
down, and it can do that while `topic_miss` rises, because refusing is now
the honest answer more often.

## Production: demand instead of caps

Workers use [`CueProducer`](../app/core/proactive/cue_producer.py),
which counts pending rows and reports pressure from the **deficit**
against `inventory_target` (`pressure_from_deficit` in
[`idle_worker.py`](../app/core/proactive/idle_worker.py)). A full shelf
means the worker is simply not admitted by the scheduler — no cap, no
counter, no config key. See [`idle-workers.md`](idle-workers.md) for
how pressure feeds admission.

`CueProducer.spoken_for()` gives a worker the subjects already in the
pool so it does not redraft one it is already holding.

This retired five config keys (`*_daily_cap` for associative wander,
interest drift, dormant interest, curiosity gradient, and forward
curiosity). [P45](../backlog/personality/shipped/perf.md#p45-retire-the-per-hour--per-day-caps-in-favour-of-satisfaction)
then retired the five remaining *speaking* daily counts on workers
that never joined the pool (world notice, away activities, idle seed,
outing, diary).

### Cues drafted from a memory row: keyed on lineage, not wording

`spoken_for()` is the right dedupe key for a worker that drafts from a
*topic label*, and the wrong one for a worker that drafts from a **memory
row** — chiefly [`ForwardCuriosityWorker`](../app/core/proactive/forward_curiosity_worker.py),
which turns a `future_plan` memory into "did that ever happen?". Two rows
saying the same thing in slightly different words are two subjects to
`spoken_for()`, so the same question queued twice. Three mechanisms keep
that closed, and the order matters — each one only has to handle what the
previous cannot.

1. **The row itself is deduped first.** The narrow restate gate in
   `MemoryStore.add` (see [`configuration.md`](configuration.md#core-memory))
   means a plan restated minutes later never becomes a second row, so
   there is nothing to draft twice from. This is where paraphrases are
   caught, because at the memory layer the two texts are directly
   comparable — at the cue layer they have already been rewritten into
   questions, and the distance between two *questions* is a much worse
   signal than the distance between the two facts behind them.
2. **`CueProducer.claimed_sources()`** reports every `payload.source_id`
   the pool has ever drafted from, in any state. A worker's own journal
   ring only remembers its last handful of drafts, so a memory came back
   around the moment it rotated out; the pool has no such horizon. The
   worker matches it against the candidate's **lineage** — the row's id
   plus the `metadata.source_ids` it absorbed during consolidation — so a
   question drafted from a row *before* it was merged still counts as
   already asked. It also skips any candidate carrying
   `metadata.consolidated_into`, since the surviving primary is in the
   same candidate list and speaks for the whole group.
3. **`CueStore.retire_for_sources()`** takes the losers' cues down with
   them. A cue outlives the row it was drafted from, so when K35's
   [`MemoryConsolidationWorker`](../app/core/memory/memory_consolidation_worker.py)
   archives a duplicate the cue built from it stays pending, asking about
   a row that no longer stands — and the primary produces a cue of its
   own, so the question gets asked twice from two rows saying the same
   thing. The worker now calls this for every row it absorbs, retiring
   those cues as `superseded` with `used_evidence="source_merged"`.

All three are **exact** matches — an id, or a set of ids — not a cosine
threshold. The one threshold in the chain lives at step 1, where it
compares the facts rather than the questions.

Separately, `ForwardCuriosityWorker.run()` checks its own stock before
drafting and declines when `inventory_target` is already met. Demand
pressure is the scheduler's admission signal, not a production limit, so
a worker admitted for other reasons would otherwise keep drafting a
near-identical question every cooldown — which is how a target of 2
became a shelf of 14.

**Retrofitting an existing pool.** The gates above prevent duplicates;
they do not clean up rows written before they existed.
[`scripts/collapse_restated_duplicates.py`](../scripts/collapse_restated_duplicates.py)
replays the restate gate over stored history and then retires the cues
orphaned by it. It is a dry run unless passed `--apply`, and it replays
the rule **sequentially in creation order** rather than clustering: a
clustering pass is transitive and will chain A-B-C on two strong links,
swallowing an A-C pair sitting well below the threshold, which the write
path can never do (when B is deduped into A no B row is left to chain
through). Stop the app first — `MemoryStore` keeps an in-memory mirror
that would otherwise overwrite the result from stale state.

## Consumption: did she actually use it?

[`CuePoolMixin`](../app/core/session/cue_pool_mixin.py), called from
post-turn. The verdict is two cheap local tests
([`echo_detector`](../app/core/memory/echo_detector.py)) — never an
LLM, because post-turn is not a place to spend a generation.

**Stage A** judges Aiko's reply. Matching is against the cue's
*subject*, not its text: a cue reads "we haven't talked about film
photography in ages" and almost every word of that is framing that will
never appear in her reply. What identifies it is `film photography`.
Matching the sentence would dilute the overlap toward a miss on exactly
the turns where she used the cue perfectly.

- No match → `release` for another try, or `expire` at `max_surfacings`.
- Match, `fulfilment=spoken` → `used`.
- Match, `fulfilment=answered` → `awaiting`, and stage B decides.

**Stage B** (`_settle_awaiting_cues`) runs on the *next* turn against
the user's message — the same two-clock shape
`SurfacingOutcomeStore` uses, because the thing being measured only
exists in the next message. No answer → released under
`reask_cooldown_hours`, or expired at `max_asks`.

The curiosity worker can also compare passages from consecutive, verified
revisions of Aiko's own fiction. A writing seed carries a short matching quote
and a revision reference from each draft. Plans alone supply no comparison.
The worker can cite a distinctive excerpt from the replacement, optionally
preceded by the exact title. The worker supplies the earlier passage from the
verified pair. Both references keep their saved revision order.
An explicit comparison can quote a distinctive fragment from each
passage in order. Both quotes must match their respective versions.
Its passage stays attributed to Aiko when it reaches the wants ledger or an
initiative turn. Older ledger entries recover the two versions from their
source cue. A writing share can settle when Aiko quotes either excerpt. A
question about the work can still arise naturally, and the share itself
requires no answer. A speaker asking to tell, read or show her something
gets the floor before a pending curiosity.

When the quiet-curiosity worker draws on a conversation summary, it reads
the account through to the end before proposing a question. The same story
can identify who a note was for and leave open why it was written that way.
The worker can pursue that remaining detail or leave the cue pool alone.
Describing or comparing something alone doesn't establish personal use.
For a brief report the worker can ask about one missing detail or pass.
It checks generated calendar dates and weekdays against the summary,
including the proposed reason and angle. An undated weekday gives no
calendar date. A narrow check catches questions that assign the reporter
a role in someone else's activity, while leaving direct questions about
involvement and opinions available.
Common first-person claims of watching, listening or visiting need
support for Aiko's own experience in the cited summary phrase.
She can still wonder how something sounded or imagine being there.
The worker can restore the capital letter at the start of a quoted
sentence. It saves the source wording.

For a generated conversation question, both the quiet cue and a want
derived from it identify the earlier summary and keep the possible
question. The worker's explanation of why the question might be useful
stays in the pool for review. It can contain speculation. Guidance on
checking the question's premise travels with the cue even when there is
only room for the short handling note.

An explicit invitation about the subject of a visible question can use
the existing turn reading. Aiko can pass, ask her own question or use a
plainer version of it. Earlier assistant guesses stay out of the evidence.
Between two viable questions the reader prefers the one adding fewer
new terms to the speaker's description. This is a wording preference,
not proof that its premise is true. Other topics, pivots and cues omitted
from the prompt do not activate this reading.

When Aiko asks a single question and the entire answer is that the
speaker doesn't know, the acknowledgment reading omits that question
for one call. It can still see what the speaker actually reported.
The transcript and delivery history stay intact. A qualification,
request or new story after the answer keeps the ordinary reply path.
This check does not settle a cue or create a memory.

A separate reading handles a short clarification about another person's
activity. It looks for a repeated subject with a more specific description
or an affirmative answer with a further statement about that person.
It responds to the speaker's words without replaying Aiko's preceding
question as evidence. An explicit new question keeps priority. Both
readings reuse the existing reply slot, with normal chat as fallback
when the structured response is unusable. A surprised echo followed
by a complete reaction can stand alone if the model adds a second
question after it.

Pending curiosity seeds can settle before Aiko sees them. A seed with an
explicit question checks a speaker's statement for an answer about the
referent and the requested property. A volunteered answer can settle it on
the same turn. A subject-directed seed can also settle from Aiko's answer.
Time and place are separate details. A time alone leaves a venue open.
An interval like "in two hours" does not name a venue. Tentative or
negated details stay open. A confirmed time can stand on its own when a
separate clause says the venue is unknown.
For coordinated questions such as “when and where”, clearly named
answers can arrive in either order across turns of the same chat.
Each answered part on the pending seed holds just a message ID and
a revision hash. Changed or missing messages lose their support.
Another speaker or chat cannot supply the other half. A more recent
statement can replace the source, and explicitly reopening a named
detail clears it. A direct denial of the earlier time or place also
reopens that part when the subject and value match the source. This
check covers short explicit restatements, including a withdrawal in
the reply to a delivered follow-up. Checking whether something changed
or ruling out a different value leaves the earlier answer intact.
These receipts track coverage only and make no
new memory or cue. Separately keyed seeds can settle independently.
While a part is supported, the quiet curiosity block and any related
want can offer just the remaining direction. They omit the earlier
motivation if it could reintroduce the full question. An answer to
either part holds the offer for the turn. This does not schedule an ask.
When the speaker explicitly asks for a connection, the reply reader can
compare an open “why” question that survived surfacing with an observed
change in their account. The initial state and result can occupy adjacent
sentences when the same part is explicitly named in both. The reader
checks the feature that changed against the older puzzle. A match can
suggest an explanation while leaving the cue open.
A conversation summary identifies the source of a question without making
the summarized event one of Aiko's firsthand experiences.
When a different story offers a possible reason for an earlier observation, the
quiet-curiosity guidance lets Aiko mention the connection if it adds to the
current story. A tentative explanation keeps the question open. A volunteered
reason must address the particular detail on the original subject to settle it.
An account of a past choice can also give its purpose directly with
“so I could” or “in order to”. This establishes what guided the choice.
Whether it worked remains open. A tentative explanation or a different
item chosen over the one in question leaves the question open.
A clear current-turn answer or an explicit change of subject holds the seed
out of the prompt. A preview spends nothing. After a completed turn, a known
answer settles the question. An unasked question held for a pivot can wait
for another opening. Mentioning the object alone leaves the question open.

Once Aiko actually asks a seed's question, she gives it one conversational
turn. If she asks about the remaining part, the earlier evidence must
still be valid when the reply arrives. A short venue reply such as
“at the theatre” needs an unambiguous place question and delivery
evidence. A short answer such as “velvet” can settle a verified material question
whose text was presented or whose question audio played,
even before “anyway” introduces a new story. If Aiko asked about two materials,
“velvet” alone leaves the object open. The pacing cue checks the direct questions
in the last reply before describing one as settled. If the user changes the subject,
declines, or gives a reply the matcher cannot substantiate, the cue expires
unanswered. A want derived from the same seed also stops offering it. A want
that outlives the passive expiry of an *unasked* seed can still hear an answer.
Topic-only seeds retain whole-turn topical matching. Question pacing guides
Aiko to follow what the user shares next and to accept an invitation to
continue. If the user answers in passing and shares news, Aiko can take the
answer in silently and react to the news. She can also pick up the earlier
detail when it explains why the story matters. Even without a phrase like
“anyway,” an answer followed by more of the story can reach the pacing cue.
It asks her to notice what the user spends time explaining and why it matters
to them. The queue settles the individual question independently.

Embeddings are shared, not recomputed: post-turn already embeds the
reply for K22 and the combined turn for the gap resolver, and
`_combined_turn_vec` caches the latter. The user's message is embedded
lazily and only when an `awaiting` row of a cosine-trusting type is
actually present.

## Cues chosen at render time (the surface-time ledger)

A whole-turn statement that the answer was exactly or just what the speaker
needed can close the exchange. Optional providers defer before spending a
cue. A repair or a result can still get through. A short answer to an open
question alone does not close it.

In the conversation outcome ledger, `item_key` identifies the cue family.
When the final prompt commits a pooled cue, `item_id` identifies that pool
row. Family-only and historical exposures use zero. A settled engagement
label describes the next turn. It does not establish that Aiko voiced the cue.
The reliability report counts that label once per family in a turn, even
when two distinct pool rows from the same family reached the prompt.

Everything above assumes a worker drafted the cue in advance and the
prompt merely claims one. The gap-return family cannot work that way.
Their arming event carries no content — `_pending_turning_over_seconds`
is a float — and *which* reflection or journal beat gets used is picked
when the block renders, against the message being answered. Drafting
ahead would throw that query-awareness away. `long_arc_callback` is the
same shape for a stronger reason: its candidate *is* a RAG hit against
the message being answered.

So the row is written at the moment it surfaces, by
`CuePoolMixin.record_surfaced_cue()`, already in `surfaced` state and
registered for the same post-turn settle. Render order becomes: take a
released row if one is pending, else run the existing picker and record
what it chose. Everything after that point is shared — a miss releases
the row, and the next render finds it via `take_pool_cue()` without
needing a second gap to arm the slot.

These types set `inventory_target=0`, which is a claim rather than a
tuning choice: **nothing stocks them, the pool is only a retry buffer.**
Two things read it. The scheduler must not see a permanently empty shelf
as a deficit to fill, and `armed_cues()` treats a released row as an
opportunity in its own right rather than requiring the slot too — the
usual slot-and-content conjunction would report them unarmed on exactly
the turn they are about to fire.

The slot itself is no longer spent on read. `_spend_gap_slot()` clears it
when the block fires and otherwise holds it for a couple of assemblies
(`_GAP_SLOT_ATTEMPTS`): a picker that came up empty means nothing
reached the prompt, so nothing was used up, and the picker weighs
reflections against a conversation that moves. Bounded because a
welcome-back goes stale and each held turn costs another picker run.

## Draft-to-surface staleness: the text is frozen, the clock is not

A pooled cue is written once and read later, and "later" is not small —
`pending` rows have surfaced **44 hours** after they were drafted. The
text does not age with them, so a worker that wrote "you mentioned this
morning that…" is putting a claim into Aiko's mouth that was true when
drafted and false when spoken. This is the same class of bug as the
untagged-memory regression (K-time10 in
[`shipped/awareness.md`](../backlog/personality/shipped/awareness.md)) but it
needs a different fix, because the staleness is in the pool row rather
than in the memory it came from.

Two mechanisms, and they anchor against **different** timestamps:

- **At draft time**, the render sites that interpolate raw `mem.content`
  into cue text (`forward_curiosity_worker.render_question_cue`,
  `follow_up_worker._plan_summary`, `self_callback.render_inner_life_block`,
  `interest_drift_worker.render_drift_cue`, `prepared_nudge`,
  `associative_wander_worker`) run `timephrase.resolve_deictics` against
  the **source memory's** `created_at` — usually weeks older than the
  draft. A memory saying "Jacob mowed the lawn today" becomes "on May 27"
  before it is ever frozen into a cue.
- **At surface time**, `CuePoolMixin.take_pool_cue` appends a short
  note saying when the thought was recorded once draft-to-surface lag exceeds
  6h, anchored on the **row's own** `created_at`. This is timing context.
  Mentioning it makes sense when the timing matters to the conversation.
  Aiko can ask directly or share the detail itself, even in the middle of
  a reply. A cue's age alone says nothing about how long she has actively
  thought about it. This note is stamped
  onto a *copy*: post-turn consumption has to judge the text the producer
  actually wrote, so rewriting the stored row would corrupt the
  used/unused verdict described above.

Workers drafting cue text should not rely on either. Both are backstops;
`timephrase.STORED_TEXT_TIME_RULE` in the drafting prompt is the actual
fix.

## Asking about an open detail

Forward curiosity (K34) drafts from the source. Aiko can ask whether a
plan went ahead, accept an answer or skip the topic. The draft's wording
doesn't establish the outcome or an earlier state. The same applies to
older drafts already waiting in the pool.

With an open question in the prompt, an invitation to ask or a statement
sharing subject words with the draft can use the existing structured reply
path. It separates the unknown from the question for an invitation and
keeps the question optional after an update. Stronger reply guidance takes
precedence. A successful read supplies the reply directly. An unusable
read can fall back to ordinary generation.

If the next turn asks why or when she asked, K47 can use that path even
during share-first pacing. Earlier statements by Aiko can supply a reason
or time. A question, the other speaker's words and the note's age cannot
do that on their own. Present interest or uncertainty is enough. This
doesn't mark the question answered or change pool selection or expiry.

## Which cues belong in the pool: the lexical-trace test

Not every conditional block should be a cue. `absence_curiosity` sits in
the middle of the gap-return family and stays off the pool; `mood_drift`
and `mood_inertia` are hoisted out of T0 like pool cues are, without
being pool cues. The line between them is one question:

> **If Aiko acts on this cue, will her reply contain the cue's subject?**

Consumption is measured by looking for the subject in what she said. So
a cue that names something — a topic, a claim, a thing she was mulling —
leaves a lexical trace when she uses it, and the pool can tell success
from silence. That is the whole mechanism, and it is what makes the
retry loop safe.

A cue that changes *how* she speaks rather than *what* she says leaves
no such trace. `absence_curiosity` is a register instruction built from
a gap duration; a warm welcome-back can be letter-perfect without
reusing a word of it. `mood_inertia` says "let the words catch up",
which shows in pacing. `mood_drift` explicitly says *don't* name the
observation. Pool any of these and every single firing scores as a miss,
which is worse than no measurement: the retry loop would keep re-showing
a cue she followed perfectly, and the per-type scoreboard would report
the feature as broken.

The rule of thumb: **if you cannot say what string you would grep her
reply for, it is not a pool cue.** Such a block can still be hoisted out
of T0 — that is what `HANDLING_SECTIONS` is for — it just carries no
ledger.

## The persona hoist

Handling text is paired to a **prompt block**, from two registries: a
pooled cue names its header in `CuePolicy.handling_section` alongside
`CuePolicy.block`, and anything else lives in `HANDLING_SECTIONS` in
[`prompt_support.py`](../app/core/session/prompt_support.py). The
sections themselves live in
[`conditional_handling.txt`](../data/persona/conditional_handling.txt) —
a companion to the persona rather than part of it, because they are the
one piece of Aiko's character text that is *not* always-on. At load time
`PromptAssembler._persona_split()` reads both files and caches the
sections; `_render_handling_notes(locals())` appends the notes for
whichever blocks rendered this turn, as a `handling_notes_block` in T6.

What stays in T0 is one short stanza (`HANDLING_PREAMBLE`) saying that
cues arrive with their own instructions attached.

This takes ~44 k characters off the always-on prompt across 51 blocks and
puts the instructions next to the thing they are about. Most of those
blocks are not pool cues at all — the mechanism started with the cue
families and then generalised, so `HANDLING_SECTIONS` now carries the
turn-taking permissions, the topic-pitch reads, the repair detectors and
the register nudges alongside them. The registry is also many-to-many in
both directions: one renderer may claim several headers, and one passage
may cover a family of blocks. See
[`prompt-caching.md`](prompt-caching.md#hoisting-conditional-instructions-out-of-t0-the-handling-notes-split)
for the general rule, the two categories that deliberately stayed behind,
and the resolution mechanism.

A section left inline in
[`aiko_companion.txt`](../data/persona/aiko_companion.txt) is still
honoured, and **wins** over the companion file, so an install that had
customised one before the split keeps its wording. The shipped persona
carries none of them.

That is also the shape of a container upgrade: the entrypoint seeds
`data/persona/` copy-if-absent per file, so an existing volume keeps its
old persona (sections inline) *and* gains
`conditional_handling.txt`, which is then ignored. The loader logs an
`INFO` line naming the shadowed headers when that happens — delete the
sections from the persona to switch over.

The headers are matched literally and `split_persona_section` is a
deliberate no-op on a header it cannot find (both files are
user-editable, so a rename must not crash a turn). That makes typos
silent at runtime — the section simply stops being hoisted and its cue
goes out with no handling note — which is why two tests check every
header: one next to the policy definitions
(`tests/test_cue_accounting.py::CuePolicyTests::test_handling_sections_exist_in_the_notes_file`)
and one next to the loader, in `tests/test_persona_hoist.py`, which also
asserts the persona is not still carrying them and that every registered
block reaches the call site.

## Watching it work

**The Cues panel** (Memory tab → Cues,
[`CuesPanel.tsx`](../web/src/features/settings/memory/CuesPanel.tsx))
lists the pool with type and status filters, backed by
`GET /api/cue-pool`. Per-type counts sit above the list. A cue flipping
to `used` arrives live over the `cue_pool_updated` WS event, so you can
watch one turn green in the same beat Aiko spends it.

**`get_cue_outcomes`** (MCP) reports the pool alongside the older reach
accounting. The two measure different things and the gap between them
is the interesting part: reach stops at "the block rendered", `used`
means the subject actually turned up in what was said. A type with
reach and no uses is one Aiko is being handed and quietly dropping —
which reach alone reads as a success.

Three numbers to read there:

- **`deficit`** — why a worker is dormant. Zero means its shelf is
  full, which is correct rather than broken.
- **`used` vs `expired`** — the real verdict on a cue type.
- **`mean_surfacings_before_use`** — the framing check. 1.0 means she
  takes a cue the first time she sees it; a number near the type's
  `max_surfacings` means the cue line is not reading as something to
  act on.

## The self-state one-shots

Two of the four self-state cues moved in the second batch, and how they
moved is worth recording because they are opposite cases.

**`self_correction`** is queued from the turn path, not by a worker: a
contradiction only exists once Aiko has said the contradicting thing.
`_maybe_arm_self_correction` composes the line (via
`self_correction_detector.render_cue`) and writes it with
`CuePoolMixin._queue_pool_cue()`, the session-side twin of
`CueProducer.publish`. The subject is the memory she should correct
*to*, never her own snippet — she is likely to quote the slip while
owning it, and matching the snippet would read repeating the mistake as
having fixed it. `ttl_hours=0.5`, because the line opens "a moment ago
you said" and that is a fiction by the turn after next.

The migration also closed a leak. The old provider cleared its one-shot
slot and *then* validated the snippet and memory text, so a hit missing
either half burned the arm having said nothing. Validation now happens
at write time, and a cue that renders empty is simply never written — so
the cooldown is not spent either.

**`self_callback`** is the full-stack case: worker → `CueProducer` →
pool → provider, plus `demand()` from shelf depth. It is also the type
that motivated `surface_cooldown_hours`, since its rarity used to come
from a producer cooldown (see above). Its `aiko.self_callback` kv ring
is still written — `get_self_callback_state` reads it, and it is the
signature source for the per-memory dedupe — but nothing surfaces from
it any more, and its `last_surfaced_at` watermark is gone.

`mood_inertia` and `mood_drift` stayed off the pool: they fail the
lexical-trace test above. They were hoisted out of T0 through
`HANDLING_SECTIONS` in the same pass, and `mood_drift`'s sampler got a
heartbeat `demand()` — full pressure until today's sample lands, nothing
after — so the lazy-sample fallback in its provider stops being
load-bearing.

## The relationship one-shots

The third batch is the one where the two mechanisms above — the shelf
and the ledger — landed side by side, and where one type declined both.

**`wellbeing_concern`** and **`shared_ritual`** are ordinary shelf
types: a worker drafts, `demand()` reports the deficit, the provider
claims. Both had a producer cooldown (7 days, 3 days) that became
`surface_cooldown_hours`. Neither keeps a wall-clock gate of its own,
but both keep a *domain* gate, which is a different thing. The concern
worker keeps `wellbeing_concern.last_signature` so an identical ongoing
pattern does not re-draft while an escalation — more nights, a new
neglect category — is a new signature and gets through. The ritual
worker keeps `aiko.shared_rituals`, the durable model of which patterns
exist and how many weeks each has run, and flips `acknowledged` when
the cue is *published* rather than when it is said: from the store's
side the only question is whether the ritual still needs an offer, and
the pool answers everything after that.

**`companion_activity`** is the C6 Level-3 intake cue. A compute-lane
worker reads the Level-2 kv reading and, when it is confident and not
idle, queues one private T6 note. It is pool-only (a queued row is the
arming signal) and is **not** on `GAP_CUE_ORDER`. The same `kind` +
`app` signature does not re-draft; a newer reading supersedes any
pending row of this type. TTL and surface cooldown are 12 hours —
ephemeral "now", not a weekly K72 concern. TurnRunner claims the row;
Live peeks the pool and never `take_pool_cue`. No MemoryStore.

**`long_arc_callback`** is a ledger type. Its candidate is a RAG hit
against the message being answered, so drafting ahead is impossible for
the same reason as the gap-return family. It is also the one type whose
`match_mode` had to be `lexical` on principle rather than by
disposition: the candidate was *selected* by cosine against the user's
message, so a cosine match afterwards is close to guaranteed and
measures nothing. `min_overlap=3` compensates for judging a
several-week-old memory by words alone.

Its retry needed one thing the gap family does not. A released callback
is about a specific old memory, and the conversation has moved on by the
next turn — re-offering "you mentioned woodworking a month ago" while
the user is talking about their tax return is worse than dropping it. So
`take_pool_cue` gets a `relevant` predicate backed by
`long_arc_callback.still_relevant()`, a lexical check of the cue's
subject against the current message. The pool holds the row; relevance
decides whether this is the turn for it. The per-session cap applies to
first claims only — a retry is the same callback, not a second one.

**`tease_ledger`** is the migration that replaced a store rather than a
schedule. K59's mock-grudges lived in one `kv_meta` JSON key with
hand-written versions of five things the pool already did — a cap, an
expiry sweep, an `offered_at` stamp, a settle pass and a re-offer on the
miss. All five went; a debt is now a `pending` row, an offer is
`mark_surfaced`, and a collection is ordinary stage-A matching.

It is worth reading for the two places the shared machinery was
*wrong* rather than merely absent. Its cues want to be **stale** —
collecting an hour after banking is a comeback, and the gap is what
makes it a callback — so it is the one type that sets
`pick_order=oldest`, and its rows go in sealed for an hour through
`hold_hours` on `add()`. And its subject is the user's quote rather
than the cue's own description, because `what` is a *constant* on the
K29 lane ("they pushed back hard on a take of yours", every time):
keyed on that, each new pushback would have superseded the one before
it, and matched on that, any reply containing "pushed", "back" and
"hard" would have settled a debt about something else.

Three gates stayed outside the policy because no field expresses them.
The humor-axis floor is a relationship read. The offer cooldown is
divided by the J11 affection-style bias, so it moves with how well
teasing lands for this user — `surface_cooldown_hours=0` and the
renderer spends it against `last_surfaced_at` instead. And the pool
supersedes on an *exact* normalised subject, which is right for a topic
slug and too strict for a quote, so banking keeps a near-duplicate
check: three shared content words against `recent_subjects()`, using
the same tokeniser consumption uses.

**`promise_followthrough`** stayed off the pool, and it is the clearest
example of the boundary. A promise is a memory before it is a cue:
`memories` holds the commitment and its lifecycle, the post-turn hook
already decides whether Aiko made good on it, and the row outlives any
single nudge. Pooling the cue would mean two stores answering "has she
dealt with this yet", which is the drift the pool exists to end. It took
`demand()` anyway — the pending slot and the arm cooldown are two kv
reads, and that is a better admission signal than a fixed interval.

## The second thought (K96)

New callbacks from a saved exchange carry the user message ID and a revision
hash. When the cue surfaces, a short original turn can accompany the thought
with its speaker and age. This keeps the actor and owner available even if
the private thought used pronouns. Edited or deleted sources invalidate the
linked cue. Older cues still use their existing handling guidance.

`second_thought` is the one type whose producer is neither an idle worker
nor the turn path itself. It is a **background job fired after the reply
has already been delivered**, which re-reads that reply against the very
context Aiko was handed and asks what she was still chewing on, or what
she had available and talked straight past. See
[`second_thought_worker.py`](../app/core/proactive/second_thought_worker.py)
for why it runs on the chat model (its input is the prefix the turn just
cached) and why it runs *after* the stream rather than before it (the
measured cost of a pre-stream call is time-to-first-token, which is the
one latency a companion cannot hide).

From the pool's side it is an ordinary stocked type, and two of its
policy fields are doing unusual work:

- **`inventory_target=2` with a turn-triggered producer.** Every other
  stocked type is drafted by a worker the scheduler admits on a deficit,
  so production is naturally slow. This one could draft on every single
  turn, so the worker checks its own stock *before* drafting and declines
  when the shelf is met — the `ForwardCuriosityWorker` precaution, for a
  producer that would hit it far faster.
- **`surface_cooldown_hours=4`.** Since the shelf refills quickly, the
  shelf cannot also be what paces the saying: a full one empties itself
  over consecutive turns, and "still thinking about what you said" lands
  once but is a tic four times an hour.

It is worth being explicit about how it differs from three neighbours,
because a fourth near-duplicate is the obvious failure mode here.
`turning_over` surfaces a between-sessions reflection when the user comes
*back* from an absence; `pre_thought` guesses what he will ask *next* and
pre-drafts an answer on the local worker model; `reflection` journals the
exchange into a memory. Only this one reads *her own reply* against *the
context she was given* — which is also the reason it is the one that can
notice a surfacing miss.

## What is not in the pool yet

Twenty-one types are pooled. Nine of them set `inventory_target=0` and
are stocked by nothing — the surface-time ledger (`turning_over`,
`sleep_return`, `away_activities`, `caught_mid_activity`,
`long_arc_callback`) plus the ones banked by an event on the turn path
(`self_correction`, `user_correction`, `fact_reversal`, `tease_ledger`);
for those the pool is only a retry buffer. The rest are drafted ahead
against a target. The remaining cue types in `CUE_SPECS`
(`self_noticing`, `absence_curiosity`, and friends) still ride their
`kv_meta` rings and are still exempt from consumption matching.

That exemption is correct for most of them, by the lexical-trace test:
"echo is meaningless for a cue, because a cue is an instruction" holds
for a tone or posture instruction and fails only for a cue that names a
specific subject.

## Reading the accounting: armed is not the same as in play

`get_cue_outcomes` reports two rates per cue and the second is the one to
trust. `reach_rate` divides surfacings by every **armed** turn — turns the
cue had material waiting. That is the honest throughput number, and for
the deliberately scarce types it is close to meaningless: a type with a
multi-day `surface_cooldown_hours` is armed on every turn of that
cooldown and can surface on none of them, so `self_callback` (240 h) read
**4%** while surfacing on both of the two turns it was actually free to.

`eligible` is armed minus the declines that mean the cue never had a
chance — `INELIGIBLE_REASONS`: `cadence_block` (its clock said not yet),
`no_opening` (it waits for a K18 lull and the conversation was moving),
`question_balance` (K47 vetoed the question-shaped cues wholesale) and
`no_stock` (arming and claiming disagreed). Everything the cue or its
lane actually *judged* stays in: `topic_miss` is the gate a structurally
unreachable cue fails forever and is the whole point of the ratio,
`lost_priority` is a competition it entered and lost, and `provider`
stays too — an undiagnosed decline must never be able to improve the
number by dropping out of the denominator.

`eligible = 0` is reported as no rate rather than zero, because "stocked
throughout and never once in play" is a finding of its own: either
correct rarity, or a cadence faster than the shelf refills.

Two rules for anyone adding a decline reason. Classify it on both sides
of that line deliberately — the default is the eligible bucket, and a
reason that belongs in the other one will quietly make a healthy cue look
broken. And keep `no_opening` distinct from `cadence_block` even though
both mean "not in play": waiting resolves a clock, and nothing resolves a
room that never goes quiet. Merging them is what left
`dormant_interest`'s one-surfacing-in-96 looking like an over-long
cooldown when the real question was whether a lull ever arrives.

## See also

- [`idle-workers.md`](idle-workers.md) — demand-driven scheduling, which
  is what `CueProducer` reports into.
- [`prompt-caching.md`](prompt-caching.md) — the tier ladder and the
  hoisting rule.
- [`app/core/proactive/cue_store.py`](../app/core/proactive/cue_store.py) —
  the state machine, in the module docstring.
- [`app/core/proactive/cue_accounting.py`](../app/core/proactive/cue_accounting.py) —
  policies, the decline vocabulary, and the armed/eligible split.
- `tests/test_cue_pool_consumption.py` — the consumption contract.
