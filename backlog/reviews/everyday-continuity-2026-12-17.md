# Everyday reasoning and continuity, 17 December

A 24-item follow-up to [the cognition queue](../plans/aiko-cognition-2026-12-15.md),
[reasoning](../personality/reasoning-surfacing.md) and
[the apartment review](home-awareness-2026-12-17.md). Local loopback
Ollama, `tranhuythang9999/deepseek-v4-pro-9b-heretic:q6k`, seeds 71
and 127, qwen3-embedding:0.6b for retrieval. Repeating a fixture checks
variation. It does not establish ordinary-use coverage.

## 1–2. Private hunches

Run `python -m scripts.hypothesis_proposal_replay --full` with the model
and each seed. The worker receives eight fictional notes and topic summaries,
reviews the sources and writes to a disposable hypothesis store.

1. **G9.** Separate the change from an explanation. The menu, its reverse,
   a change in observation order, the crowded hall, sign and mixed batch
   yielded six hunches at 71 and five at 127. All eight routine or explained
   controls abstained. The mixed batch picked the unresolved music observation.
2. **RS8.** Check both readings and the suggested question. The original
   hall question assumed a noise change. A first guard also lost a legitimate
   layout paraphrase. The narrower check lets that through. When the draft
   labeled Mira's own guess about her action as Aiko's, the common actor in
   both readings and the quote restored attribution. At 127 a draft described
   Aiko's menu choice as the user's, including in the prose. Both attempts
   were rejected rather than rewriting the idea. All model calls finished.
   One question still imagined the music swelling and some guesses add
   motives. The checks are deliberately limited. No change to ask frequency
   or to previously saved guesses.

The worker selection passed 196 tests and 22 subtests, followed by 17
focused tests and three subtests after the actor check.


## 3–8. Questions about a decision or a test

Run `python -m scripts.everyday_continuity_replay` with the same model
and seeds. Each case seeds an adjacent fictional exchange where needed
and checks the saved TurnRunner reply in its own SQLite database. Short
synthetic persona, no production history, retrieval or worker writes.
The expectations describe what to inspect by hand. Routes distinguish
a checked comparison from model output. Use `AIKO_REPLAY_GROUP` with
comma-separated CN IDs for a subset.

3. **CN14.** The first replay suggested spooler maintenance. Both seeds
   now compare print speeds, avoid reasking a known count and let a
   request for a poem take over. One comparison after the update used
   the time the queue cleared instead of the printer change. This tests
   an invited check, not spontaneous hypothesis delivery.
4. **CN19.** Originally Aiko saw no downside even after the cutoff.
   Both early/late pairs now give the right order without claiming the
   place will sell out. All four are checked replies, zero chat calls.
5. **CN21.** Both seeds now use the panel or recognize the blocked
   reading rather than open the case. One adds "front" without support.
6. **CN22.** Both originally blamed the combination. After keeping the
   decisive clause with its result, both distinguish a symptom seen
   only together from one already present with grain alone. No invented cause.
7. **CN23.** A first guide assumed familiarity with the new route or
   introduced choreography. Both final pairs make the benefit conditional
   on unfamiliarity and separate knowing the route from the connection gap.
   Limited to matching the explicitly named subject of the earlier reason.
8. **CN24.** Both now distinguish advance and later warnings. One still
   calls the decision "perfectly logical" and one equates availability
   with awareness. Timing improved, judgment remains open.

The practical selection passed 150 tests. These are narrow extensions
of existing comparisons and single-turn guidance, with no background calls.


## 9–11. What actually changed between us

Same runner, groups CN67,CN68,CN71. Nine cases per seed, checked the
final replies. The first complaint guide itself sounded like a question
and got "Which one do you mean?" on both sides. The revised wording
keeps the target clear.

9. **CN67.** Both seeds now leave repair unknown after a joke instead of
   claiming resolution. Both accept "we're okay". Acceptance with lingering
   hurt still goes through the existing opinion reader and stays unsettled.
10. **CN68.** Both separated an interruption by someone else, feedback
    to Aiko and an ambiguous annoyance. One direct complaint ran through
    the existing stream path twice. Both direct replies made a small
    commitment, one about brevity rather than listening.
11. **CN71.** Both kept their differing view of the ending while welcoming
    the debate, recognized explicit convergence and let a request to stop
    stand. One left the door open to revisit later.

258 tests and nine subtests passed. These checks cover what Aiko says in
the moment. They do not measure mood recovery, durable repair evidence,
concepts or recall after restart.


## 12–21. Everyday conversation

Same runner, CN31,CN38,CN41,CN42,CN47,CN49,CN52,CN53,CN54,CN56.
22 situations per seed. The two support groups include the normal
implicit need provider and assert that it actually ran. The first
fixture lacked its memory settings. An empty provider result made a
request for one step look like a model failure.

12. **CN31.** Both accepted an unplanned resemblance and an intentional
    pairing of images without assigning a conductor to the birds.
13. **CN38.** Appreciation remained local. Both accepted an invitation to
    challenge a rushed decision. One also wanted another invitation.
    No later decision tested here.
14. **CN41.** Both switched from listening to one check of the rota and
    stopped planning on request. Existing support path sufficed.
15. **CN42.** Both waited, guessed on invitation and recognized the answer.
    Both inferred a long search for the missing chess piece. Duration open.
16. **CN47.** Space stayed quiet. An invited opening is now unfinished
    instead of supplying a subject like the sky. Tests conversational space
    only, not the separate question of volunteering a memory.
17. **CN49.** Names introduced with two descriptions in one turn were
    missed. Then earcons on valid structured answers caused a second
    generation that crossed the two stories. Both pairs now use one
    supported reaction without transferring a studio, assigning an
    ambiguous role or inventing a location. The specific replies were
    quite general. The memory writer did not change.
18. **CN52.** Borrowing and rejoining stayed distinct. Both welcomed a
    return without treating the loan as membership.
19. **CN53.** Both recognized doing a previously avoided activity and
    treated the same ordinary crossing as routine. A repeated detour
    can still get a made-up ritual or be confused with the crossing.
    A generic steer about avoidance did not fix that and was removed.
20. **CN54.** Hosting once didn't replace the usual preference. Both
    accepted an explicit change without attributing it to a new craving.
    One described hosting as quite a commitment.
21. **CN56.** Both recommended trees for shade and the canal for sun.
    A shorter steer made both pick shade for sun. Removed it and reran.
    Invented wind, temperature and dryness remain open.

510 tests and 20 subtests passed. These are checks of adjacent replies,
not evidence of long-term learning or spontaneous everyday frequency.


## 22–24. Optional connections in ordinary news

Used `python -m scripts.personal_connection_replay` with groups
`competition`, `reactions`, `fresh-reactions` and `transfer`, same seeds.
The runner now checks saved text and reports model routes. The first
group includes a populated index and competing statements. The others
isolate a single verified statement. Selection and reply are scored
separately. No changes to retrieval thresholds, learning or the live database.

22. **Who remembered what.** Both populated pencil-kit replies imagined
    drawing birds without giving the giver credit for remembering. Ties
    stayed unmarked in both insertion orders and could still inspire an
    idea. Explicit explanations can be welcomed. Both clay explanations
    got credit. One camera and one telescope reply at 127 still put the
    use on the giver's side, including a guess about visibility. Several
    thanks sounded alike. The unrelated pivot got no marker, although one
    reply volunteered an unsupported scene.
23. **Description and contact.** The original clay, wood and wool answers
    included holding something, feeling it or setting it down. Final pairs
    imagined a use or welcomed the thought without claiming actual touch.
    Wood had no retrieval marker on either run. The ordinary gift guidance
    still applied. One wool reply implied an earlier imagined scarf.
    These tests do not confirm inventory, actions or a new saved memory.
24. **What caught her attention.** An incidental find used the structured
    observation reader rather than the ordinary news instruction. Both
    crane reactions now mention flight. A complete opinion about a book
    no longer gets an extra "Like" prefix. One checklist draft claimed
    Mira had described wings. The existing filter kept that out, leaving
    a generic reply. The other seed compared the checklist to a map.

Across the final selections there were 44 adjacent-turn cases, 19
personal-connection cases and ten hypothesis batches per seed. With
two seeds that's 126 saved conversation replies and 20 worker batches.
These are reviewed examples, not an accuracy estimate or 24 closures.

## Combined verification

The dependency selector reached over 16,000 tests through common chat
modules. The focused run across all 22 changed files covered the worker,
comparison readers, support, relationship, associations, prompt assembly
and tool turns. 1,310 tests and 41 subtests passed. 15,128 tests were
deselected. One Starlette test client deprecation warning. The separate
personal news run passed 346 tests. Lint, web type checks, whitespace
and documentation links passed. No live conversations or settings used
as fixtures.
