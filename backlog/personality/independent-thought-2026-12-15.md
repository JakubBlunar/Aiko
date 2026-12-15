# Independent thought, curiosity and continuity · 15 December 2026

These checks exercise existing pilots with fresh fictional histories. They
are not estimates of real conversational frequency. Ordinary-use and
deployment gates in [concepts](concepts.md) and [reasoning and surfacing](reasoning-surfacing.md)
remain open. No companion histories or settings are inputs.

Unless noted, normal conversation cases use
`python -m scripts.choice_chat_replay --dated-cases independent_thought_cases ITEM --seed 127`
with local `baytout3/qwen3.5-uncensored:9b`, a short fictional persona,
temperature zero, 8192 context and a disposable store per case. Where
listed, a second seed checks repeatability. Numbers refer to histories per seed unless
otherwise specified. A checked answer can use no generation. Worker
trials use the script and scope listed under the corresponding item.

The batch covers 25 checks including two L94 comparisons. The final
managed run across 23 test files passed 638 tests and 3 subtests.
Focused tests and affected selections were run per change, with
representative suites for high fan-out imports. Lint passed.
These counts cover automated checks. The reply assessments below
are manual readings of local model output.

**Ordinary observation**

These checks still need real conversations.

- Compare v4 shadow choices with what really helped, including turns
  with no useful extra concept. Keep selection in shadow and the L56
  comparison offline. Check whether L94 adds useful judgment beyond
  its examples before widening its role.
- Check whether a curiosity is genuinely new, whether a volunteered
  answer settles it and whether the next turn stays with a new story.
  Keep experimental invitations offline. Count skipped invitations too.
- Watch for unearned feelings, invented ownership and wordy replies to
  narrow requests. A cited observation can still be interpreted wrongly.
  Preserve the existing observation windows for self-directed projects
  and real conversation follow-ups.


## RS10 · Separate timing clues from choices and honor the requested task

All seven RS10 cases ran at seeds 127 and 211. Before the fix a time
reference looked like a second choice. The replay now weighs the earlier
flood warning, asks about the original basis when only a later result
exists, and asks which decision when there are two. Knowing the type of
decision alone prompted a question about the missing ending. When invited
to create instead, the porters responded to danger or safety and the
late-only scene used neither meaning. Four single generations and three
checked replies per seed. The creative instruction guides viewpoint,
without guaranteeing story details.


## RS3 · Spend one shadow slot on repeated wording

The local concept_lead_replay passed 20/20 comparisons after 19/20
before. Different roots for the identical canal walk label took 54 of 54
estimated tokens before and 27 after. A distinct flood limit still led
the pair (53/53). Regression tests cover scope, subject and visible pins.
Only shadow receipts change (v4). This does not measure live reply quality.


## RS8 · Distinguish grouped observations from explicit retractions

In preview_hunch_replay --repeats --followup at seed 127 the four fresh
reports went from 1/4 to 4/4 joint checks. Both orders of conflicting
groups left the explanations open. All quick favored the network.
After "Scratch that" the reply initially disagreed with the worker.
Labelling a replacement alongside the old reading still failed. Passing
the replacement as the reading fixed this case on rerun. In all four
the worker retained message 4, its full observation and both original
predictions. Plain replies speculated about resource limits. The reader
still relies on interpretation outside narrow trial wording.


## L51 · Recover the checked result in everyday recaps

In diagnostic_return_replay --everyday --seed 83 the ordinary post-detour
recaps initially lost the sources and reversed the plate diagnosis.
Three days later all three now cite the right result (microphone 13,
corrected press 7, microphone 13) without another foreground call.
The free follow-up inspected the original plate and mentioned possible
ink trouble. The laptop got its own question. Tests check nine-day
expiry, source edits and new requests. Initial open troubleshooting
can still ask for detail or speculate.


## L56 · Compare an old method against the resources available now

At seed 127 the three costume cases in independent_transfer_replay
scored 1/3 on the old selector and 3/3 including status on the staged
selector. It cited statement 2, selected the wood finish test for the
spare strip, withheld it for the blocked costume and asked about an
uncertain scrap. Plain advice included testing on the forbidden garment.
The same guidance with topical context also worked for the spare.
Useful gating evidence, no unique gain from the analogy. Keep offline.
The fixtures also check that the earlier trials survive unchanged.


## L94 · Preserve the setting when contrast is the appeal

In self_pattern_replay --worker at 127 the blind comparison dropped
the intense setting and added movement or design. The reviewer now sees
both whole observations for explicit contrasts. The dance and song
produced a gentle moment within intensity. A held-out print and garden
produced a pale focus against darkness. A returning detail carried to a
mural. All three used IDs 1 and 2, kept both original reasons and chose
the expected example in both arms. Different appeals yielded no parent.
One source-only explanation used second person. Parent inputs used
10–20 fewer tokens, with no demonstrated decision advantage. The source
arm now runs even after abstention. These are proposer and choice probes.


## L94 · Read the cost of a value without importing a personal trait

The first self_pattern_replay --worker at 127 described contributors
as vulnerable. Asking for an extra check on the supplied claim still
accepted that trait. The existing second pass now derives a fresh rule
from explicit tradeoffs without the first label. After removing an
example that primed generic choice, both pairs (IDs 1 and 2) kept the
cost of access or publication control. Both source and value arms
chose optional payment and an individual veto. Free time versus free
admission yielded no parent. Wording still drifted toward ownership of
creative work in the photo example. Check finer distinctions and ordinary
synthesis before drawing conclusions about prevalence.


## L95 · Trace who introduced a shared planning habit

In interaction_origin_replay --case garden --arm invited requested
explicit at 127, three acceptances of Aiko's idea produced no guide.
User requests yielded a history of requests (notes 2 and 3), and an
expressed preference yielded a preference (note 3). Three days after
synthesis each active guide surfaced on both open and named garden
invitations, neither on direct instructions or the canal question.
All 12 short replies were inspected. Generic answers still invented
local features and occasional speaker labels. The notes were seeded,
so this checks attribution, lifecycle and retrieval only.


## L43 · Keep excitement and a request for clarity together

In five delayed L43 turns the plain arm explained the keeper at
length. With the ordinary feedback provider enabled, losing the thread
in long explanations produced one detail about the keeper's reading.
Temporary fatigue kept enthusiasm without brevity, secondhand feedback
and withdrawal supplied neither signal, and the current request
suppressed both. The one-word control still included an article
("A lighthouse"). Tests check the originating ID. This is a scoped
impression of feedback, not a lasting verdict about either person.


## L57 · Distinguish a requested return from a run of free choices

In pursuit_chat_replay --seed 127 all 21 checked replies matched
and a topic switch went to the model. A requested reading session
reported time spent reading. It left the earlier pursuit at sources
2, 4 and 6. With two free writing choices and one request, moving the
request to the end preserved the shift. A single free choice or missing
opportunity did not support it. No change to activity selection.
The ordinary two-window sketching review remains open.


## L87 · Keep a reported exception separate from personal experience

In writing_curiosity_replay --summaries the three trail contrasts
initially lost an exception and assumed both a hike and authorship.
The seed reader now checks presumed use and can restore sentence-start
capitalization from the source. At 127 it saved two thoughts on the
unexplained marker and none on the explained version. At 211 it saved
none and one respectively. Neither uniform account invented an exception
or claimed the speaker drew it. Some speculation still addressed the
reader or assumed details of a drawing. Keep semantic quality open.
These are stored cues, not delivery tests.


## L88 · Ground craft questions in the two alternative drafts

At 127 in writing_curiosity_replay --stored-drafts, a sound change
initially cited the question instead of the passage. Another draft
mistook an imagined event for experience. The final prompt separated
the versions. A comparison quoting fragments of both in order now
also passes verification. All four revisions supplied distinct references
and matching quotes. The plan supplied none. The bell-to-silence question
asked about a reader's sense of time. A different question called the
rattles rumbles. The citations verify wording, not the interpretation.


## L89 · Recognize the purpose of an earlier choice

In craft_choice_replay --section reasons at 127 the four new wall
pairs had one recorded ask each. The baseline expired all four. An
explicit past choice with "in order to" now settles as answered. Plans,
uncertainty and choosing a different item remain unanswered. All eight
replies were inspected. Both arms used the same opening, and the
uncertain case assumed completion. This fixes settlement only. Leave
the experimental pacing cue offline and check those replies separately.


## L90 · Connect a before state to a reported result across sentences

Six clue-origin replies in companion_contribution_replay with both
persona snapshots at HEAD, seed 127. Previously the stamp result
yielded no connection. It now offered a possible clue to the concert
poster, without claiming a shared viewing or a known cause. Planning
to add ink yielded no connection. Both open cues remained pending.
An answered cue stayed used and absent. The baseline replies used imagery.
Tests also compare a stiff door with a different part and an untried plan.
This covers short named parts and explicit result clauses.


## L92 · Match craft talk to verified drafts during optional inspiration

In draft_experiment_replay at 127 the kite case initially failed to
offer a technique. Both arms now see the scene remark and verified
draft. Aiko chose to display a memento or change the atmosphere,
leaving the opening intact across reopen. Only the guided arm saw
the experimental invitation. Another author's draft gave neither
arm an invitation or a verified passage. Later answers recognized
the match and the missing draft, though one called it "your" draft
and one overgeneralized from matching endpoints. The three controls
distinguished a changed opening from an unchanged or proposed one.
No evidence yet of a spontaneous revision in the new case.


## L67 · Show both excerpts when leading chat dates tie

In three normal turns the initial tie showed only spoon carving.
Afterward both carving and clock restoration appeared with two dates
each, leaving duration open. Repeating the carving message on one date
still put clocks first. Across three dates it put carving first.
These are checked replies, with no inference. This can only compare
words in the shortlist, not rank the importance of different experiences.


## L71 · Follow explicit reports about a replacement activity

Five Friday histories. The initial replies guessed the stories
faded in both the stopped and unknown versions. Guidance alone
varied, even claiming continuity in the unknown case. The reader
now retrieves explicit later status by replacement name and can
quote short reports or leave a bare switch open. Four checked replies
and one generated reply separated both continuations, both endings
and the unknown. The free reply added "you sound wiped" without a
source. Keep affect attribution and natural delivery under review.


## L72 · Offer a present choice after reconsidering an activity

Initially the fallback always chose a recent activity and an
unconstrained reconsideration invented a week of remembering a melody.
The final three turns kept Aiko's own fairy-tale reason with the cookbook,
chose a possible recording next time when the reason was Mira's, and
chose songwriting after Aiko changed her mind. The last phrasing
("only part ... still feels alive") is stronger than needed.
Nine shared_future_cases controls (L72 and FUTURE) kept the map,
puzzle and season distinct. The new suggestion about building a puzzle
tower could imply a particular format. Generating a present choice
can use one normal answer where there was previously a fixed reply.


## L73 · Replay a pause and a hint before handing over the same clue

Both multi-turn histories passed without a change. A hint
focused on "sleep" and six letters. The pause got "Take your time."
Each invitation to guess then produced "harbor" in a single call.
Introducing another crossword asked for its clue. Five ordinary
turns in two stores. This checks handoff, not general puzzle accuracy.


## L75 · Invite signs of preparation or aftermath in joint fiction

Initially one finished concert swelled into life. A broad still-life
hint lost the tending action in a greenhouse. The narrower focus
kept both sets of preparations and both endings in the theater and
hall across speaker orders. All 12 turns including cognition_independence_cases
used two lines in one call. The greenhouse got heat and freshly raked
soil. Timing was clearer than physical plausibility. Wet ink from
a final bow, the repeated opening about velvet seats and an inference
about a caretaker's intent remain weak. Keep creative quality open.


## L49 · Join direct message roots to extracted observations in shadow

In test_concept_evidence_lineage a direct message initially
left the replay incomplete. The same words via memory and dialogue
now give one known group. A separate report four days later, extracted
twice and deduplicated, gave two groups after reopening and loading
the store, with one memory and the original two edges. Assistant
reflections, wrong owners and private sessions supplied no votes.
Deterministic SQLite replay only. This accounts for identity, not
agreement with the claim, and leaves frozen history and scoring alone.


## L50 · Honor explicit withdrawals and identify the speaker of a commitment

Two selector tests first surfaced a withdrawn promise. Ordering
the relevant direct messages fixed selection but at 127 the readback
claimed the user's promise as Aiko's. The revised heading named the
speaker correctly in three probes (127, 211, 71). In all eight final
commitment_scope_replay contexts the separate routine remained.
Renewal, renewal after withdrawal and a different withdrawal kept the
user's promise and read it back correctly. The other five omitted it.
Without a statement, replies still treated absence as definite. These
are local embedding, selection and short answer checks with seeded
edges. They do not establish that extraction will link every withdrawal.


## L52 · Replay overlapping support pairs through correction and restart

In test_concept_dependencies a generalization about small trials
kept one sufficient pair after correcting one of three choices.
It was retrieved after reopening. Correcting the source common
to both pairs removed it from the warm nearest results without
changing its label or confidence. Adding a fourth choice alone did
nothing. Registering a new pair restored it, with both prior pairs
still invalid. The existing ledger passed this deterministic SQLite
replay. Evidence selection and semantic judgment were supplied.


## L84 · Weigh both reasons when a new benefit is possible

Across independent_thought_cases and cognition_transfer_cases
with --show-reading, the initial live show replies replaced
improvisation with generic uniqueness. A broader rewrite sometimes
assigned a fan's taste to Aiko. The final change covers only possible
benefits. In 13 single calls the five pressure comparisons cited no
new reason. All four potential access comparisons quoted that benefit
and retained the earlier interaction reason without assuming anyone
watched. She still switched for rotation, jazz and printing. The
unchanged definite-benefit path still overstates outcomes with
"ensures" and can add unsupported group input.


## L93 · Separate enjoying a topic from experiencing it together

Four normal replies with --show-reading separated definite and
tentative printing, retained the image of leaves and left Mira's taste
open when asked 16 days later. The separate unconstrained readback
invented shared viewing or a preference. Keep experimental split
readback offline.

In association_correction_replay --arm current the initial label
implied shared observation. The revised task describes enjoyment
of discussion. Prefilling the pair of IDs in the request led to an
unrelated maps and riddles pair being accepted at 127. The final
request names the topics to compare and leaves the citations blank.

At 71, 97 and 127 all 24 positive trials (frost, sound, glaze and map,
each with a definite or tentative report) stored only sources 1 and 2.
Each survived invalidation of the guess and the report, then lost
support after both enjoyment sources were invalidated. All 12 neutral
and unrelated controls abstained. These are repeated fixtures with
synthetic engagement. Some labels still omit the concrete source of
the image and the format encourages similar openings. This checks
dependencies and targeted recall separately from spontaneous use.
