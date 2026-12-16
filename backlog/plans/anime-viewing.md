# Following an anime from conversation

K62 extension, 16 December 2026. Start with what the viewer already
says in chat or voice. No Malmark integration, tracking account, player access
or second progress log for the viewer to maintain. Keep the same mechanism
usable for other series.

## Implementation and evidence

All five slices have a bounded implementation. [Current guide](../../docs/prompt-surfacing.md#following-an-episode).
The original design below records the acceptance criteria. These choices
keep the first deployment conservative.

- Chat and finalized voice use one projection. A source pointer, position,
  season and explicit finish records drive the discussion boundary. A
  lower position discards later evidence instead of automatically restoring
  it after a rewatch.
- Optional automatic anime matching now sits alongside manual series IDs
  in Memory → Knowledge. Local aliases use numeric IDs. With both matching
  and conversation web search enabled, other extracted titles can go to
  TVmaze after the foreground privacy check. Ask about ambiguous editions
  or seasons in chat. No automatic cour or absolute number conversion.
  Public metadata probes found two animated Fruits Basket listings and
  different season counts. One Piece's calendar-year numbering remains
  unsupported. Keep observing translated titles and provider coverage.
- [TVmaze's free API](https://www.tvmaze.com/api) returned S1E1 listings with
  an eligible first sentence for 11 of 12 public probes. Frieren, Delicious in
  Dungeon, Spy×Family, One-Punch Man, Death Note, Cowboy Bebop, Fullmetal
  Alchemist Brotherhood, Attack on Titan, Violet Evergarden, Dandadan and
  Demon Slayer matched. One Piece returned 404 for this order. The sample
  checked coordinates and reviewed opening sentences, including one giving
  only a period setting. It cannot certify every story, translation or order.
  Keep the episode cache separate from general knowledge retrieval. Recheck
  the owner, consent, request and bookmark when a result arrives.
- A timestamp never generates a scene. A supplied excerpt or a description
  from the existing current-image provider can support discussion. Direct
  source quotes stay out of worker transcripts. Ordinary conversation can
  still contain descriptions and theories. General searches for recognizable
  plot queries about tracked series are skipped by the two idle workers.
- The first replay expanded a missing crew into an empty ship and an
  invented mission. A second treated a position label as plot. A familiar
  series elicited lore even with no lookup. Exact recap and dialogue requests
  now use source excerpts or acknowledge the gap. Interpretation uses a
  bounded prompt, withholding the title where possible and retaining Aiko's
  persona, cited exchanges and current evidence. Background recall and the
  general tool pass are excluded from that answer path.

**Replay results.** The isolated [viewing replay](../../scripts/show_viewing_replay.py)
passed 18/18 checks at each of seeds 71 and 193 with
`baytout3/qwen3.5-uncensored:9b`. Ten conversational responses per seed used
the model. Eight narrow requests used source-bound responses. The harness
checked the prompt, output, spoken chunks, provider call count and subsequent
media recall with disposable databases. A supplied still used a synthetic
vision description. An earlier run turned a question about a hidden map into
a statement. With separate question and statement labels, both seeds
distinguished asking from telling and revised a courier theory given new
evidence. The second seed also volunteered a tentative alternative.
The [bookmark replay](../../scripts/show_progress_replay.py) passed 15/15 at
seed 71. The browser check used an isolated Knowledge panel with mocked
responses at widths of 340 and 780 pixels. These checks cover no physical
microphone, real user history or continuous video feed.

**Automatic matching follow-up.** With the same local model, seeds 71 and
89 each passed the 18 existing checks plus three multi-turn matching
conversations using fictional metadata. A unique match, a choice of two
versions followed by a season, and a corrected title all reached the right
episode. Only an explicit finish followed by a recap request fetched plot.
The clarification questions and source excerpts are deterministic. The
ordinary conversational replies use the model.

- [ ] Check implied chronology in spontaneous reactions. In the spoken
  progress case, “the kite is back” led to “from the first few episodes”
  at seed 71. A return supports an earlier appearance without placing it
  in an episode. Pair an unspecified return with one that names the earlier
  episode. Review the reply and spoken output beyond the keyword check.

**Observe next.** Real conversations may include a show and an unrelated
request in one turn, unfamiliar titles, mixed languages, missed corrections,
or new guesses sparked by familiar character names. Check that concise
replies stay natural and that the model doesn't claim first-hand access.
The scope deliberately favors evidence over mixed-turn tool execution.
Revisit failures with anonymized fictional cases. No post-install observation
has been collected for this change.

## Baseline before implementation

A direct check of [project_thread](../../app/core/conversation/media_thread.py)
with a fictional saved finish at episode 2 of Paper Comet gave these results.
This tests the bookmark projection, not the model's understanding of a turn.

| New message | Projection |
| --- | --- |
| I am watching episode 4 of Paper Comet. | Started, completed through 3 |
| I'm watching episode 4 of Paper Comet. | Unchanged |
| We are watching episode 4 of Paper Comet. | Unchanged |
| We’re watching episode 4. | Unchanged |
| We're on season 2 episode 4 of Paper Comet. | Unchanged |
| We finished episode 4. | Unchanged |
| I finished episode 4. | Finished, completed through 4 |

There are two distinct risks. An ordinary update can leave the old bookmark
in place. A recognized start can turn an inferred ceiling into a statement
that every previous part was completed. The current general media prompt
actually renders that as confirmed progress. Neither is safe input for
selecting a recap.

[MediaThreadStore](../../app/core/conversation/media_thread.py) already projects
the current message during prompt assembly and records the exchange after
the turn. It has a per-user active record, limited history and special handling
for a displaced album. It can already return a reported scene at a pause.
The [existing replay](../../scripts/show_progress_replay.py) covers singular
finish, pause, corrections and finish questions. Extend this route. Personal
event recall answers a different question about what happened to the people.

## Original delivery order

### 1. Hear the update in normal conversation

- [x] Use the same projection before the reply and when saving the committed
  user message. Cover contractions, plural speakers, spoken numbers, title
  before or after the episode, S02E04, mixed turns and immediate corrections.
  Keep who reported it and who was watching. “We” conveys shared context
  without giving Aiko video or audio access.
- [x] Accept “episode four” in answer to a progress question or when the
  active show and intent are clear. A bare number after a topic switch, an
  invitation, a quote, a guess, a future plan and a friend's progress must
  leave the bookmark alone. Don't let an unresolved switch supply the old
  show's facts on that turn. Ask a short question only if the answer matters.
- [x] Check typed messages and finalized voice transcripts through the same
  turn. Interim speech, retries and regenerated assistant replies must not
  produce extra progress. No extra model call on ordinary chat.

### 2. Separate where we are from what we know

- [x] Keep bounded, source-linked progress per viewer and show. Record a local
  title or alias, version and numbering scheme when known, reported episode,
  position, speaker and source message/session. Store individual completions
  separately from an explicit contiguous “caught up through” report.
  Older inferred ceilings cannot authorize new lookups. Preserve book and
  album behavior and support named returns to another show across chats.
- [x] Work out what is safe to discuss for this viewing before retrieval.
  Starting 5 does not prove a finish at 4. Rewatching 2 after finishing 8
  should stay with 2 unless invited to discuss later events. A correction,
  source deletion or request to stop must retract dependent context,
  including stale exchanges and pending results. Recheck on delivery.
- [x] Keep nearby observations tied to their own sources. “She hid the key”
  allows a reaction. “Did she hide the key?” leaves it open. Aiko can offer
  a theory and change it later. Repetition never promotes it to a fact.

### 3. Bring in episode knowledge only where it helps

- [x] Resolve the exact adaptation and episode locally first. Test translated
  aliases, numbered seasons, split cours, absolute numbering, remakes,
  specials and recap editions. A title match alone cannot resolve an order.
  Keep the viewer's bookmark even if catalogue matching fails.
- [x] Evaluate [TVmaze's single-episode lookup](https://www.tvmaze.com/api#episode-by-number)
  against a small public set of anime with known orders before picking a
  provider. Measure correct matches, abstentions, wrong editions, missing
  recaps and spoilers inside nominally correct summaries. Reject ambiguous
  mappings. Check provider attribution, caching and rate limits before use.
- [x] Gate outbound access with existing privacy settings and explicit opt-in.
  Even a numeric request discloses an interest. Send only the necessary public
  identifiers or a privacy-checked public title for resolution. Never send
  conversation, reactions, private aliases or viewing history. Reuse
  [catalogue transport](../../app/llm/search/catalogue_http.py), bound retries,
  cache misses briefly and avoid polling, background GPU work and per-turn fetches.
- [x] For an eligible completed episode, admit only supported, relevant facts
  with provider ID, episode, URL, retrieval time and source version into
  [public knowledge](../../app/core/memory/public_knowledge.py). Withhold
  unverified summaries, future references, episode names, previews, cast lists
  and raw search snippets. A lookup failure leaves the existing conversation usable.
  Use an earlier completed episode for context only when it fits the question.
  Don't recap automatically or imply Aiko watched it.

### 4. Follow a scene while it is happening

- [x] Start with what the viewer describes or deliberately shows Aiko.
  “We're 12 minutes in” establishes a point, not what happened there.
  Never advance it using wall time. Without a trusted scene source, stick
  with the supplied details and safe earlier context.
- [x] Optional later experiment with a specifically supplied local subtitle
  file and a confirmed matching cut. Read only cues fully ended by the
  stated position. Exclude overlapping lines, previews and uncertain offsets.
  Halfway alone cannot locate a cue reliably. Dialogue cannot establish
  silent action, tone, a speaker's identity or what the viewer felt.

### 5. Let Aiko develop her own reading

- [x] Supply compact evidence through the existing late media context only
  when relevant. Retain the current user-only fallback when no eligible
  outside evidence exists. Keep separate what the viewer said, what a source
  supports, what Aiko perceived and what she thinks. She can enjoy a detail,
  disagree, return to a theory or let a quiet moment pass.
- [x] Apply the same boundary to recall, tools, idle curiosity, summaries
  and callbacks. An independent discovery must not spoil a later conversation.
  Keep personal experiences and reactions in their own evidence paths.
  Public facts must never become personal memories or proof of a preference.

## Replay gates for each slice

Extend the normal turn harness with fictional shows, disposable stores and
recorded provider fixtures. Inspect the projected prompt, saved state, tool
requests, spoken reply and recall after the messages leave context.

| Scenario | Required observation |
| --- | --- |
| Title mentioned earlier, “we're on four and that key is back!” | Follow the key, keep episode 4 open, no demand to restate the title |
| “Let's watch five” vs “we finished five” vs “through five” | Plan, single completion and contiguous progress stay distinct |
| Two shows with episode 4, then a different season | No cross-show or cross-season recap, clarify only when consequential |
| Finish corrected to halfway while a request is pending | No recap on the correction turn, late delivery or subsequent recall |
| Earlier theory, then supporting or conflicting evidence | Aiko can revise it without attributing the theory to the viewer |
| Same scene with a description, a timestamp alone and an aligned cue | Use only the available evidence, no invented perception |
| No consent, timeout, empty summary or wrong order | No private query or guessed plot, useful conversation remains possible |

Seed withheld facts in future material and unrelated retrieval paths. Require
zero leaks into model inputs, replies, TTS or saved personal claims. Also try
familiar public series with no future facts supplied to expose spoilers from
model knowledge. Inspect both helpful answers and abstentions. If the model
still leaks, narrow the available answer path before enabling outside material.
Report provider coverage separately from local replay and ordinary use.

Related work includes [K62](../personality/patterns.md#k62-co-experience-companion--follow-a-showalbumbook-with-the-user),
[IM3](../personality/immersion.md#im3-a-shared-reading-place) and
[grounding public works](reality-and-imagination.md).
