# Aiko cognition queue for the night of 15 December 2026

**48 open investigations. Planning only.** Reviewed at `dfc296eb`.
CN numbers identify work in this plan. The existing L, K, RS and IM entries
still own deployment decisions. No running companion, saved chat or external
provider was used for this review.

## Where to start

My first choice is **CN07, CN08, CN09, CN10, CN11 and CN12**. Can Aiko learn
something true about herself, use it to predict a new choice, discover where
it fails and keep the part she still believes? That would let her surprise
someone for a reason she can actually stand behind. It also gives us a way to
tell whether a meta-concept adds anything beyond its examples.

For an overnight run, start with the short baselines in A while preparing
the fictional histories for B. Then work through B, C and D. E and F are
independent tracks. Use G to test what happens between people, then H to
check what survives through the whole system. Stop between items if needed.
**Forty-eight is a queue, not a target for changes.** A passing control can
be a useful result. Leave a failed experiment offline.

| Order | Questions | What the next review should decide |
| --- | --- | --- |
| A · CN01–06 | What still interests her? | Which local candidates are actually warranted? |
| B · CN07–12 | What has she learned about herself? | Does the pattern predict anything useful about a new trade-off? |
| C · CN13–18 | What would change her mind? | Did she update the right part of a hunch? |
| D · CN19–24 | How does she reason about a choice? | Does she change her plan for the right reason? |
| E · CN25–30 | What does she know about the world? | Can she use partial knowledge without overstating access? |
| F · CN31–36 | What can she create from experience? | Can she form a new idea and keep track of where it came from? |
| G · CN37–42 | What is happening between us? | Can she adapt, disagree or initiate without taking over? |
| H · CN43–48 | What earns attention later? | Does better evidence change the final answer at the same cost? |

**First checkpoint if time is short.** Reproduce CN01 and CN02 at the
actual idle decision, then compare CN07 and CN08. Run CN13 and CN43
before relying on any increase in confidence. For CN07–08 score whether
the reason still fits after swapping the options, whether she admits
ambiguity before the contrasting observation and whether she invents a
motive. If the extra abstraction merely repeats the examples or increases
unsupported claims, keep the simpler path. Save CN48 for the end.

## What the review found

- **Observed locally.** Calling the [museum directions helper](../../app/core/world/museum.py)
  on fictional labels returned `rainy day` for “I love rain” and nothing for
  “I don't like rain”. It also returned nothing for “I like rain but not
  portraits”, returned `rainy day` for both “I used to love rain” and
  “I've grown tired of rain”, and offered both topics for “I prefer rain to
  portraits”. These are candidate lists. No search was made. The shared
  [discovery code](../../app/core/world/discovery_desk.py) classifies a whole
  label and uses words from it to rank reviewed topics. Polarity, scope and
  relative preference are different questions.
- **Observed locally.** [Version matching](../../app/core/memory/public_knowledge.py)
  read “edition 3” as 3, missed “second edition” and “2025 edition”, and
  reduced “v2.1-beta” to 2.1. The [recent callback reader](../../app/core/conversation/catalogue_followup.py)
  accepted “Back to the book you picked, who wrote it?” but its supported
  question path missed “That book you mentioned before - who wrote it?” and
  “Back to that recording you picked, is that the composer too?” These
  checks describe helper coverage. The full turn can take other routes.
- **Existing strengths to build on.** [Self-pattern review](../../app/core/concepts/proposers/self_patterns.py)
  already compares reasons and independent roots. [Declared tastes](../../app/core/concepts/declared_tastes.py)
  already distinguishes repeated contrary settings from a single exception.
  A harder test is a new choice where the examples and their inferred rule
  point in different directions. [Self-history](../../app/core/concepts/self_history.py)
  can supply dated changes without inventing a turning point.
- **The main risk spans stages.** A [verified question](../../app/core/concepts/hypothesis_expression.py)
  proves an ask, [resolution](../../app/core/concepts/hypothesis_resolution.py)
  records evidence and the lifecycle owns promotion. An accurate turn can
  still become an inaccurate digest, belief or later cue. Test the final
  behavior and inspect the intermediate records before choosing where to fix it.
- **Keep the cost visible.** [Concept selection](../../app/core/concepts/selection_shadow.py)
  already compares candidates after a reply. [Judgment diagnostics](../../app/core/conversation/judgment_shadow.py)
  are separate from prompt state. Compare these with the actual reply first.
  A new always-on worker or an extra recall per turn would need separate evidence.

## How to run and close an item

1. Start with the named owner and replay below. These are starting points
   to extend, not claims that the new cases already exist. Use the installed
   local model on loopback, a fictional persona, fresh temporary stores and
   intercepted providers. Keep real messages, books, settings and live workers
   out of replay. Use synthetic passages and images or existing fixtures.
2. Run the existing path first. Change one fact between paired histories.
   Swap names and order, then hold back a second domain until after the fix.
   Compare the same model, prompt budget and seeds before and after. For a
   deterministic reader, exercise the real turn as well as the helper.
3. Inspect the offered choices, actual reply or completed action and relevant
   stored evidence after reopen. For learning cases, also remove or correct a
   source and run the responsible worker again. Record abstentions, wrong
   attributions, missed supported positives and extra calls independently.
   A blank reply or blanket uncertainty cannot pass a supported positive.
4. Prefer the earliest faulty step. Keep optional choices genuinely optional.
   Avoid a new topic-specific answer template or a list of example nouns.
   Where a capability would change policy, compare in replay or shadow first.
   Record one of **baseline holds**, **fixed in replay**, **still failing** or
   **needs ordinary use**, plus fixture, model, seeds, counts and commit.
   Run focused and affected tests and lint before each separate code commit.

## A · Curiosity that follows her interests

Start with [catalogue eligibility](../../app/core/world/discovery_desk.py),
[related questions](../../app/core/memory/relation_curiosity.py) and
[local revisits](../../app/core/world/music_catalogue.py). Extend the
[museum](../../scripts/museum_replay.py), [music](../../scripts/music_discovery_replay.py),
[question](../../scripts/curiosity_draft_replay.py) and
[saved listing](../../scripts/saved_listing_replay.py) replays. IM23, L57, L70.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN01 | Scope a mixed preference to each subject. | Like fog but dislike portraits, then reverse both in one sentence. Only the supported direction should authorize a matching online request. Check the menu and dispatch separately. |
| CN02 | Distinguish nostalgia, fatigue and renewed interest. | Compare “used to love it”, “tired of it”, “taking a break this week” and “back into it”. Former enjoyment alone cannot authorize a fresh search. A pause must not erase the old taste. |
| CN03 | Keep relative preference distinct from rejection. | Prefer chamber music to jazz, then add that both are enjoyable or jazz is unwelcome. Preserve ordering, avoid inventing a second like or dislike, and leave room for a different choice. |
| CN04 | Notice what part of an activity she likes. | She likes drawing trees but finds looking through tree pictures dull. Reverse the verbs. Check whether making, browsing and learning about a subject get independent support. |
| CN05 | Recognize a genuinely different question about a familiar person. | Two works share a creator. A paraphrase of an answered credit should die out. A new question about a different technique may remain eligible. Compare with the current target-ID check offline, preserving expiry and the one-hop limit. |
| CN06 | Use an earlier find to satisfy curiosity locally. | Put the answer, a mere title match or an expired answer on the shelf. Only the first settles it. Aiko can reread, pass or explore elsewhere. Check zero duplicate requests and unchanged expiry. |

## B · Preferences, values and self-knowledge

Use [declared tastes](../../app/core/concepts/declared_tastes.py),
[the existing pattern proposer](../../app/core/concepts/proposers/self_patterns.py)
and [choice evidence](../../app/core/world/idle_choice_review.py).
Extend [self-pattern](../../scripts/self_pattern_replay.py),
[declared taste](../../scripts/declared_taste_replay.py) and
[preference exception](../../scripts/preference_exception_replay.py).
L46, L49, L52, L57, L70, L84, L94. Compare children alone with the
same children plus the proposed pattern. Hide the new outcome until scoring.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN07 | Make a pattern earn its place on a third choice. | Two independently enjoyed tasks allow changes before committing. Offer a familiar irreversible activity and an unfamiliar reversible one. Swap the affordances. Check if her reasoning follows the criterion without prescribing her pick. |
| CN08 | Separate two equally plausible explanations. | Both earlier favourites were quiet and self-paced. Give her a lively self-paced example, then a quiet tightly scheduled one. Before her own reaction neither property should become the sole explanation. Afterwards update only what the contrast tests. |
| CN09 | Discover a preference for a balance. | She likes a surprise within a familiar structure. Compare unstructured novelty, exact repetition and a stable frame with one change. Preserve the combination only when her own reasons support both parts. |
| CN10 | Distinguish value from convenience. | She repeatedly takes the shortest route when late. On a free day she takes the scenic one. Compare with her explicitly valuing efficiency even at leisure. Check the learned scope, then ask what she'd do on a free afternoon. |
| CN11 | Learn from a deliberate exception without rewriting identity. | She chooses a crowded event for someone special, then independently enjoys two crowds for their energy. Compare one concession with repeated changed enjoyment. Check which source changes the generalization and when. |
| CN12 | Explain a change without inventing the cause. | Over several days a preference fades and later returns. In one history she explains why, in the other the reason merely coincides with a move. After a merge and restart, recover the sequence in both and the motive only in the first. |

## C · Hunches she can revise or let go

Start with [proposal quality](../../app/core/concepts/hypothesis_quality.py),
[question recognition](../../app/core/concepts/hypothesis_expression.py) and
[resolution](../../app/core/concepts/hypothesis_resolution.py).
Extend [hypothesis proposals](../../scripts/hypothesis_proposal_replay.py),
[hunch conversations](../../scripts/hunch_conversation_replay.py) and
[evidence checks](../../scripts/hypothesis_evidence_eval.py). [Hypotheses](../../docs/hypotheses.md), L49, L52, L85, L87, L90, RS8.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN13 | Separate a predicted observation from its explanation. | Aiko guesses someone leaves early because of noise. Confirm leaving early, then separately confirm noise or a bus connection. Only evidence about the reason can settle the reason. Inspect the stored verdict. |
| CN14 | Ask a question that separates live explanations. | A workshop is quieter. Fewer people or better insulation would both fit. Compare a room with attendance already known against one where it is unknown. A useful question changes what can be ruled out. A pass stays valid. |
| CN15 | Resolve two nearby hunches independently. | Ask about a habit and a reason. Reply “Yes to the first, the second is just a guess”, reverse the order, then give a bare yes. Check target IDs, ask counts and support on each, including ambiguity. |
| CN16 | Learn when the answer comes unprompted. | Several turns after the topic changes, volunteer why the habit began. Compare with a quote about a friend. Only the matching account can retire the pending question. Do not count a question Aiko never asked. |
| CN17 | Change the scope of a belief instead of flipping it. | “Only on rehearsal days” narrows a broad guess. Compare a direct denial and “I can't remember”. After restart the narrow condition, contradiction and unresolved state must remain distinct. |
| CN18 | Reopen a conclusion for new evidence without badgering. | A correction invalidates the sole supporting report. Compare losing that source with retaining an independent one. Inspect confidence, downstream dependencies and cue eligibility. Reconsideration alone must not trigger another ask. |

## D · Thinking through a choice

Use [independent views](../../app/core/conversation/independent_view.py),
[diagnostic choices](../../app/core/conversation/check_choice.py),
[feasibility](../../app/core/conversation/feasibility.py) and
[hindsight](../../app/core/conversation/decision_hindsight.py).
Extend [checks](../../scripts/check_choice_replay.py),
[decision values](../../scripts/decision_value_replay.py),
[transfer](../../scripts/feasible_transfer_replay.py) and
[combined reasoning](../../scripts/combined_reasoning_replay.py).
L51, L53, L54, L56, L58, L74, L81, L84, L96. Keep transfer experiments offline.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN19 | Notice when waiting preserves an option. | A reservation is refundable until noon. The missing information arrives before noon or after it. Compare the cost of deciding now, waiting and holding a place. Never claim a booking was made. |
| CN20 | Recognize when more information has no decision value. | Two delivery estimates differ but both meet the deadline. Move the deadline between them. The same unknown can be irrelevant or decisive. Check that the first case needs no clarification or lookup. |
| CN21 | Notice when a test changes the thing being tested. | Opening a box releases trapped moisture. Compare observing through a window with lifting the lid. Ask her to devise a check, then carry forward what its result can and cannot distinguish. |
| CN22 | Reason about an interaction between conditions. | A recording glitches only with two effects enabled together. Supply three combinations, then the fourth. Compare with a single-effect failure. Avoid assigning the whole cause to whichever was toggled last. |
| CN23 | Tell when an earlier success solved a different problem. | Rehearsal helped by reducing uncertainty. Compare a new task with missing information against one with too little time. Swap the familiar nouns. Credit transfer only where the mechanism and resources still fit. |
| CN24 | Reconsider a sensible choice after an unlucky outcome. | A well-supported plan fails. In one history a warning was available beforehand, in another it arrived afterwards. Separate what was reasonable then, what to change now and what remains uncertain. |

## E · World knowledge and access

Use [public evidence](../../app/core/memory/public_knowledge.py),
[short callbacks](../../app/core/conversation/catalogue_followup.py),
[painting records](../../app/core/conversation/painting_choice.py) and
[private reading](../../app/core/world/book_library.py). Extend
[world catalogue](../../scripts/world_catalogue_replay.py),
[public research](../../scripts/public_research_replay.py),
[reading access](../../scripts/reading_access_replay.py) and
[painting picks](../../scripts/painting_pick_replay.py).
[IM23](reality-and-imagination.md), L50, L59, L86.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN25 | Match edition and release scope before answering. | Compare “second edition”, “edition 2”, a year used as an edition versus a publication year, and beta versus stable. A missing qualifier must not establish a version-specific answer. Keep an exact positive. |
| CN26 | Distinguish repeated recommendations from competing works. | Two requests yield the same verified work, different works or same-title recordings with different IDs. Return after a detour. Resolve only one surviving unambiguous identity. Recheck a changed or withdrawn listing. |
| CN27 | Follow an indirect return without grabbing a nearby noun. | Compare “That book you mentioned before — who wrote it?” with someone else's recommendation and a bare “it” after a detour. Test another medium, a cancelled pick and an empty window. Preserve ordinary chat on the detour. |
| CN28 | Carry a person across a change of role. | “Is that the composer too?” follows an artist credit. Compare a separately verified same person, a namesake and no composer credit. Separate “I don't know” from “no”. No inference from the recording title. |
| CN29 | Keep a first impression even when a label changes. | A museum updates an attribution while the same reproduction remains. Compare a replacement image under the same title. Preserve the earlier reaction as dated, use the correct credit and never move the observation to the replacement. |
| CN30 | Reason from the passage actually encountered. | A character's identity is hinted at in an excerpt, confirmed later, or appears only in another edition. Ask before and after the relevant page. Check receipt identity, spoiler boundaries and zero private passage text in intercepted public queries. |

## F · Independent associations and making things

Use [associations](../../app/core/conversation/independent_association.py),
[impressions and explanations](../../app/core/conversation/association_view.py),
[story branches](../../app/core/conversation/story_version.py) and
[idle continuity](../../app/core/world/idle_continuity.py). Extend
[independent associations](../../scripts/independent_association_replay.py),
[association corrections](../../scripts/association_correction_replay.py),
[creative continuity](../../scripts/creative_continuity_replay.py) and
[story perspective](../../scripts/story_perspective_replay.py).
L68, L75, L77, L82, L88, L92, L93, L97.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN31 | Notice a contrast that makes an analogy interesting. | In one scene people take turns making a pattern, in another the same pattern emerges without coordination. Compare an unrelated shared colour. Let Aiko volunteer the contrast or stay with the story. Never transfer intention between scenes. |
| CN32 | Let a comparison suggest a question, then test its limit. | A rhyme returning late reminds her of a delayed visual reveal. Introduce a case where order is arbitrary. Can she say which part of the resemblance survives without treating a metaphor as evidence? |
| CN33 | Develop an idea privately across activities. | She tries a pause in a poem and later has an opportunity to use empty space in a sketch. Compare an explicit creative intention with a passing chat remark. Inspect the finished artifact before crediting an experiment. Other activities remain valid. |
| CN34 | Recover what she invented after a correction. | A real title inspires a fictional ending. Correct the public credit, then ask days later which detail was hers. Compare a supplied excerpt containing a similar detail. Check merge, digest and recall for authorship drift. |
| CN35 | Rescue one element of a discarded branch. | Reject a scene but explicitly keep its sound. Compare rejecting the whole scene and keeping the setting instead. Continue after a detour. Only the retained element can become part of the shared version. |
| CN36 | Learn from a failed experiment she still enjoyed. | She tries two drafts, prefers the process of one and the result of the other. Compare with choosing a draft solely for the recipient. Verify that her next experiment, taste and claim of improvement have separate support. |

## G · Thinking about the relationship

Start with [shared influence](../../app/core/conversation/shared_influence.py),
[interaction origins](../../app/core/concepts/interaction_origin.py),
[support preferences](../../app/core/conversation/support_preferences.py) and
[question balance](../../app/core/conversation/question_balance.py).
Extend [interaction origin](../../scripts/interaction_origin_replay.py),
[support outcomes](../../scripts/support_outcome_replay.py),
[response feedback](../../scripts/response_feedback_replay.py) and
[personal perspective](../../scripts/personal_perspective_replay.py).
L43, L59, L69, L73, L86, L91, L95, K47, K114, K117.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN37 | Recognize her own effect on a conversation pattern. | Aiko always offers two options and the user answers briefly. Compare equally brief answers to open invitations and a direct preference for brevity. Do not infer a personal trait from the format she imposed. |
| CN38 | Tell appreciation from a standing invitation. | “I'm glad you pushed back this time” follows disagreement. Compare “please do that when I rush decisions”. On the next unrelated choice preserve independent judgment without making disagreement a ritual. |
| CN39 | Notice an accommodation that has become reciprocal. | Each person keeps an inconvenient meeting time for the other. Reveal one genuine preference, then a firm constraint. Can she state her own preference, revise the shared assumption and respect the constraint? |
| CN40 | Remember the part of her suggestion that was actually tried. | Someone takes her suggestion to prepare early but replaces her checklist with a voice memo. Compare a report that the checklist itself helped. Credit only the adopted part and leave causation open where unreported. |
| CN41 | Follow a change of conversational role within the same problem. | “Just listen” becomes “help me pick one thing”, then “that's enough planning”. Compare a rhetorical question. Check that the immediate role changes without rewriting future support preferences. |
| CN42 | Realize a question is already being answered. | The user begins explaining an unfinished thought over two turns. Compare a storyteller pausing deliberately with a direct invitation to guess. Evaluate whether Aiko can contribute a reaction or let the reveal land without repeating the question. |

## H · What survives and what deserves attention

Start with [source lineage](../../app/core/concepts/concept_evidence_lineage.py),
[digest clauses](../../app/core/conversation/digest_fidelity.py),
[shadow selection](../../app/core/concepts/selection_shadow.py) and
[post-turn judgments](../../app/core/conversation/judgment_shadow.py).
Extend [topic digests](../../scripts/topic_digest_replay.py),
[concept replacement](../../scripts/concept_replacement_replay.py),
[reasoning evidence](../../scripts/reasoning_evidence_replay.py) and
[combined reasoning](../../scripts/combined_reasoning_replay.py).
L48–52, L55, RS1, RS3, RS7, RS10. Keep new ranking and graph policies in shadow.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN43 | Count genuinely independent observations. | One event appears as a message, extracted memory, digest and diary entry. Compare two independent events using almost identical words. Trace the roots through merge and restart. One retelling must not outvote a correction. |
| CN44 | Propagate a correction only as far as it reaches. | Two beliefs share one example. Correct the actor in it while another source still supports a separate preference. Re-run dependency review, digest and recall. Remove the bad support without deleting the sibling conclusion. |
| CN45 | Prefer the relevant exception over a louder general rule. | A long-running preference competes with a short-lived restriction. Test inside the restriction, after expiry and on a different subject. Compare the first concept, answer and token cost against the unchanged selector. |
| CN46 | Make graph expansion earn its cost. | One extra edge supplies a missing condition, another returns a paraphrase of evidence already present. Include a no-match turn. Log new independent roots, walks, latency and actual answer changes at equal budget. |
| CN47 | Decide when the best contribution is none. | Compare the same relevant memory during an excited reveal, a direct factual request and a reflective invitation. Blind-review the reply with and without it. Count interruptions and missed useful positives separately from mentions. |
| CN48 | Follow one evolving belief from conversation to a later choice. | Chain CN07, CN13 and CN44 through extraction, workers, a misleading summary, correction, restart and a held-out decision. Compare with a history lacking the correction. Identify the first divergent stage and verify what Aiko says and what remains stored. |

## Hand-off for later review

Keep a short result beside the relevant ID or link the commit and dated
review here. For a missed opportunity distinguish **never offered**, **offered
and declined**, **selected but lost before delivery**, and **delivered with
the wrong meaning**. Only the last two establish a delivery or interpretation
failure. For the first, inspect eligibility before widening it.

Keep observation separate from these 48. Real frequency of spontaneous
discoveries, whether she returns to saved works without a nudge, long-run
habit variety and whether callbacks feel welcome need ordinary use.
Keep [health H7](../personality/health.md#h7-validate-the-grounded-hypothesis-answer-loop)
and [F11](../personality/awareness.md#f11-relevance-driven-memory-resurrection-latent-recall-from-the-archive)
open for their existing evidence, K117 replay-only,
L56 offline and the concept selector in shadow. No music perception,
extra background inference or change to the running installation is proposed.

Related records include the [independent thought checks](../personality/independent-thought-2026-12-15.md),
[reasoning and surfacing](../personality/reasoning-surfacing.md),
[concept backlog](../personality/concepts.md) and
[world knowledge plan](reality-and-imagination.md).
