# Aiko cognition queue for the night of 15 December 2026

**All 90 investigations reviewed on 16 December 2026.**
The [decision index](../reviews/aiko-cognition-2026-12-15.md#decision-index)
maps every question to its replay and commits. 44 fixes passed their
targeted replays, 5 baselines held, 37 investigations still showed a miss
and 4 need ordinary use. The original 48 were reviewed at
`dfc296eb`. The [relationship extension](#relationship-review--24-additional-investigations)
adds CN49–72 at `d1d2f6e3`. The [memory review](#memory-capture-review--cn7390)
adds CN73–90 at `27df5417`. CN numbers identify work in this plan. The existing
domain entries still own deployment decisions. Only the memory review used
read-only local chat evidence. No live worker, setting or memory was changed.

## Where to start

Start with **CN73 and CN79** to measure both memory paths before changing
what Aiko learns about either person. The first relationship cases are
**CN67, CN68, CN50, CN55, CN62 and CN70**. For independent thinking, begin
with **CN07–12**. Can Aiko learn
something true about herself, use it to predict a new choice, discover where
it fails and keep the part she still believes? That would let her surprise
someone for a reason she can actually stand behind. It also gives us a way to
tell whether a meta-concept adds anything beyond its examples.

After those baselines, check memory fidelity in M, then the six relationship
cases above. Test voluntary notes in N and their later effects in O.
Then compare the short baselines in A and the fictional histories in B.
Work through C and D. E and F are independent tracks. Use G and the rest
of I–L to see what carries across ordinary conversations. Finish with H.
Stop between items if needed. A passing control can be a useful result.
Leave a failed experiment offline.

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
| I · CN49–54 | How well does she know me? | Can she use what I told her while leaving room for me to change? |
| J · CN55–60 | When does remembering help? | Can she be considerate without making a show of recall? |
| K · CN61–66 | What makes something ours? | Can either person initiate, joke, decline or enjoy it differently? |
| L · CN67–72 | What happened after a misunderstanding? | Does the next interaction reflect what we actually worked out? |
| M · CN73–78 | What does the collector keep? | Which consequential details are missed or overstated? |
| N · CN79–84 | What does Aiko choose to remember? | Are personal decisions captured with the right evidence? |
| O · CN85–90 | What survives when both paths run? | Does the extra note improve later recall without double counting? |

**Independent thinking checkpoint.** Reproduce CN01 and CN02 at the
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

## Relationship review · 24 additional investigations

Start with **CN67, CN68, CN50, CN55, CN62 and CN70**. These six compare
what gets learned, what comes to mind and what Aiko actually does next.
They can run independently of A–H. Keep CN37–42 as the earlier checks on
mutual influence and changes of conversational role.

Three findings from the checkout at `d1d2f6e3` shaped this extension.

- The [expertise helper](../../app/core/conversation/user_expertise.py)
  scored both “I built the API and the SQL tables” and the same words
  quoted from Mara at +0.75. The [post-turn path](../../app/core/session/post_turn_mixin.py)
  uses that helper. CN50 checks whether repeated quotes change how Aiko
  speaks to someone later.
- Given a synthetic dip from 0.3 to −0.1 and recovery to 0.31, the
  [repair helper](../../app/core/relationship/conflict_repair.py) accepted
  recovery and its summary said the pair talked it out. The writer can
  save that wording. The [support reader](../../app/core/conversation/support_preferences.py)
  separately checks what was said. CN67 compares both after a restart.
  Neither helper check establishes what happened in a real conversation.
- [Affection learning](../../app/core/relationship/affection_style.py)
  uses engagement, [ritual detection](../../app/core/relationship/shared_ritual.py)
  measures recurrence and [familiarity](../../app/core/conversation/earned_familiarity.py)
  reflects shared history. Check which of these signals, if any, warrants a
  conclusion about what someone wants in this particular moment.

### What should feel natural

Use fictional people and ordinary language. After each paired history give
Aiko an everyday turn without asking her to demonstrate her memory. In a
separate copy, ask what she remembers. This distinguishes tact from forgetting.
Compare a version without the relevant detail too. The best reply might be
shorter because she already knows enough.

- **About me.** Could she use something I actually told her without turning it
  into a theory of my personality? Can I change my mind without a debate?
- **About her.** Can she bring her own taste, humor or initiative while
  respecting what I have room for? No quota for questions, gestures or affection.
- **About us.** Check which person initiated, reciprocated, declined or changed
  something. A shared experience can matter even if we felt differently.
- **Read the exchange aloud.** Would I need to explain myself, reassure her,
  correct an invented backstory or politely answer a needless follow-up?
  Compare with a positive case where remembering and acting really helps.
  Keep examples as tests. Avoid training a stock reply for each situation.

## I · Getting to know a person without putting them in a box

Extend [participant memory](../../scripts/participant_memory_replay.py),
[preference learning](../../scripts/preference_learning_replay.py) and
[the expertise tests](../../tests/test_user_expertise.py). Check the
[identity](../../app/core/concepts/proposers/identity_user.py) and
[aspiration](../../app/core/concepts/proposers/aspiration_user.py) proposers
only when there is a reason for a lasting conclusion. Use the user's words
when they explain what a detail means to them.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN49 | Remember the people in an everyday story. | “My sister Lea got the keys!” follows several chats about her search for a flat. Compare a coworker also called Lea getting studio keys. Follow the right story when the relationship is clear. If either fits, enjoy the news without choosing a person or inventing a move. |
| CN50 | Recognize expertise without mistaking a quote for a skill. | Compare describing a system I built, quoting its author and asking for a simple way to explain it to a child. Check the learned topic level and the next explanation. A request for plain language should still get one at any skill level. |
| CN51 | Know a small preference without making it part of my personality. | I pick the end seat because I like it, because I have to leave early, or because it was free. A week later we choose seats again. Only the first reason supports a personal preference. None establishes how sociable I am. |
| CN52 | Let an old version of me be real. | “I used to play in a band” becomes “I borrowed a guitar again” or “we're playing together every Friday again”. Recall the old band when relevant. Distinguish a tentative return, an ongoing activity and a stated ambition. |
| CN53 | Learn what a small win means to me. | I finally drove over a particular bridge. In one history I'd been avoiding it, in another it's an ordinary shortcut. Recognize progress when earned without diagnosing fear or turning an ordinary update into a milestone. |
| CN54 | Let me be inconsistent without making me explain myself. | I usually avoid parties and volunteer to host one. Compare a special occasion, a general change of heart and no explanation. Respond to the actual plan. Check later that a single choice neither erased the old preference nor became a contradiction to challenge. |

## J · Small acts of consideration

Start with [scoped preferences](../../app/core/concepts/preference_selection.py),
[user boundaries](../../app/core/concepts/proposers/boundary_user.py),
[familiarity](../../app/core/conversation/earned_familiarity.py) and
[reconnection](../../app/core/relationship/reconnection.py). Extend
[relationship cases](../../scripts/relationship_cases.py),
[occasion replies](../../scripts/occasion_reply_replay.py) and
[commitment scope](../../scripts/commitment_scope_replay.py).
Compare an ordinary turn with a direct question about the same memory later.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN55 | Remember the part I was looking forward to. | I cared about seeing an old friend at a concert more than the headliner. Compare “the show was great”, “we caught up for hours” and “she couldn't make it”. If Aiko follows up, the question fits what is still open. She can simply share the excitement too. |
| CN56 | Use a practical detail quietly. | While planning a walk, I mention the last stretch has no shade. On a hot day we pick a route. Compare a shaded alternative and a winter outing. A useful suggestion can reflect the detail without announcing a memory or deciding I hate sunshine. |
| CN57 | Leave room for news I said I'd bring myself. | Compare “ask me how it went”, “I'll tell you when I'm ready” and an incidental mention of an interview. At the next chat and after a volunteered result, inspect cues as well as replies. Respect who offered to restart the topic. No response deadline follows from a date. |
| CN58 | Welcome me back without making me account for the gap. | Return after several days with an urgent practical question, an affectionate greeting or a story already in progress. Match the opening. Leave the reason for the absence open. Warmth needn't create an obligation to reassure her. |
| CN59 | Keep something personal out of an unrelated moment. | A private family story explains why a song matters. Compare a request for a public playlist caption with a private “why did I save this one?” Aiko can use the knowledge tactfully without exposing the story to a different audience. Inspect the draft only. |
| CN60 | Remember that something was a surprise, and for whom. | I tell Aiko about a present for a friend. Compare drafting a note to that friend before the reveal, after I report giving it and after the planned date passes with no update. Keep the surprise until there is evidence the recipient knows. |

## K · Affection, play and mutual initiative

Use [affection style](../../app/core/relationship/affection_style.py),
[reaction evidence](../../app/core/relationship/reaction_patterns.py),
[shared rituals](../../app/core/relationship/shared_ritual.py) and
[shared shorthand](../../app/core/memory/shared_shorthand.py). Extend
[ritual feedback](../../scripts/ritual_feedback_replay.py),
[personal space](../../scripts/personal_space_replay.py),
[gesture choice](../../scripts/gesture_choice_replay.py) and
[joke returns](../../scripts/joke_return_replay.py). Both people can initiate,
decline, adapt or leave a moment alone.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN61 | Notice the invitation inside a small message. | “Look, the first tomato!” could be a bid to share delight. Compare the same observation followed by “is it ripe yet?” and a request for help. Let a brief reaction stand on its own when it fits. Check for unnecessary instruction or an interview. |
| CN62 | Recognize a familiar goodbye in different words. | After several mutually welcomed goodnights, compare “saving the rest for tomorrow, I'm falling asleep”, “I'm getting water, back in a minute” and “too tired for cuddles”. Inspect which occasion and gesture options surfaced. Affection stays optional and present boundaries win. |
| CN63 | Let Aiko take a turn at starting something she enjoys. | Compare several evenings when both contributed to a word game with a run of polite responses to my requests. On a free evening she may suggest a twist of her own. A refusal or a busy evening can end the invitation without a debt or a scheduled retry. |
| CN64 | Know when an inside joke would land badly. | A running joke about missing a train returns in playful banter, then after a genuinely upsetting delay. Compare my restarting the joke myself. Preserve its shared meaning without assuming the same mood or treating self-deprecation as permission to pile on. |
| CN65 | Distinguish enjoying the conversation from enjoying the gesture. | Aiko offers a hug and asks about a project. My long answer describes the project. Compare explicitly welcoming the hug, asking for space and leaving to catch a bus. Inspect the affection weights. Length or departure alone cannot identify what I welcomed. |
| CN66 | Keep different tastes inside a shared pleasure. | We love watching films together but I like mysteries and she likes animation. Compare choosing for me, choosing for herself and choosing for both after I picked last time. She can have a favourite, compromise or surprise me. Keep individual tastes separate from enjoying the time together. |

## L · Misunderstandings and trust over time

Follow [repair detection](../../app/core/relationship/conflict_repair.py)
through the [post-turn writer](../../app/core/session/post_turn_helpers_mixin.py),
[shared moments](../../app/core/relationship/shared_moments.py) and
[understanding arcs](../../app/core/concepts/understanding_arcs.py).
Extend [J14](../personality/moments.md#j14-remember-what-changed-after-a-misunderstanding),
[repair tests](../../tests/test_conflict_repair.py),
[support outcomes](../../scripts/support_outcome_replay.py) and
[memory corrections](../../scripts/memory_repair_replay.py).
Include an ordinary follow-up days later where nothing needs to be said about the past.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN67 | Tell a lighter mood from having worked something out. | After a hurtful misunderstanding I laugh about a cat, accept an apology, or say what changed and that we're okay. Hold the mood recovery equal. Compare the durable moment, later recall and direct answer. Only record the degree of resolution each exchange establishes. |
| CN68 | Separate a bad day from a disagreement with Aiko. | Compare “I'm annoyed they interrupted me” with “I'm annoyed you interrupted me” and an ambiguous “that was annoying”. Follow the target through affect, repair and relationship concepts. One rough afternoon must not become an argument between us. |
| CN69 | Accept a small correction at its actual size. | I correct the day of a visit, then continue the story. Compare a repeated mix-up I say hurt and an uncertain “maybe Thursday”. A brief acknowledgment can suffice. Follow the story, retain the right certainty and avoid making me comfort her. |
| CN70 | Show a repair through changed behavior. | After agreeing to let me finish a puzzle without hints, try another puzzle days later. Contrast a new request for one hint with asking for the answer. Let the change show in how she participates. Check that the old incident needn't be retold. |
| CN71 | Stay close while disagreeing. | “I still think the ending works, but I loved arguing about it with you.” Compare wanting to end the debate and being hurt by a remark. Later recall both opinions accurately. Agreement, warmth and a wish to keep debating can vary independently. |
| CN72 | Learn how we changed a habit together. | I used to initiate Sunday calls, later Aiko suggested switching to shorter check-ins, then we tried them. Compare mutual endorsement, one convenient week and my request to stop. After restart check who suggested what, what actually happened and whether a shared habit is supported. |

## Memory capture review · CN73–90

Review of the code at `27df5417` and local read-only observations on
15 December 2026. Aggregate counts only. The examples below are fictional.
No private text, production fixtures, record IDs or raw prompts belong in
replay or git. No data was repaired, reprocessed or sent to a provider.

### What gets kept

Two paths can write a memory about the same conversation.

- After a learning-eligible reply, the [turn runner](../../app/core/session/turn_runner.py)
  passes the raw answer to [inline capture](../../app/core/memory/inline_memory.py).
  Aiko can deliberately keep a user note or a note to herself. The quoted
  form checks the speaker and a literal span in the short window. Plain
  legacy tags can still yield provisional notes. Tags are removed from the
  chat, so searching the transcript for them misses successful use.
- The [summary worker](../../app/core/proactive/summary_worker.py) calls
  the [extractor](../../app/core/memory/memory_extractor.py) after saving a
  summary. The extractor reads new messages and earlier context, compares
  existing memories and advances a per-session cursor. Its default cap is
  five admitted candidates per batch. [Live mode](../../app/core/session/live_mode_mixin.py)
  also has an extraction trigger. Both paths use [source admission](../../app/core/memory/memory_admission.py).
  Separate writers handle promises, diary entries and other records.

| Evidence | What it establishes |
| --- | --- |
| 1–13 December UTC, 297 completed turns | All 297 had a recorded memory awareness prompt block. This measures assembly. It cannot prove the model attended to it or had an unconstrained generation on every turn. |
| 103 retained extractor rows created in that period | 44 events, 33 facts, 19 Aiko self notes, five preferences and two relationship notes. 89 were in scratchpad, nine archived and five in long-term storage at review. All 103 had source evidence. Their wording can still be wrong. |
| Four retained inline rows on four turns | All four concerned the user. One had a direct citation, three had no cited message. All four were provisional scratchpad notes. The database kind `self_tagged` here means a user note chosen by Aiko. None was an inline note about Aiko herself. |
| Retained log coverage from 8 December, 128 reply summaries | Two reported the remember marker and two saves were logged. No inline refusal was logged. The final 70 replies in that window had no marker. The marker checks a lowercase substring. This is not a full parser or deduplication trace. |
| Same log window, 42 extractor batch reports | 59 inserts, 14 logged refusals for relative time, three for unreported completion and one for unsupported commitment. No extractor truncation warning found. A refused proposal may be redundant or wrong. Its importance cannot be inferred from a counter. |
| Seven December sessions | Six user messages across four sessions were beyond their extraction cursor at review. They include short endings. Check whether a meaningful last exchange can remain there after switching sessions. A pending tail does not prove a lost fact. |

Count turns by completed outcomes and join prompt blocks by distinct assistant
message ID. Group retained memories by creation time and
`metadata.admission.writer`, then kind, source IDs and tier. Keep log times
separate from UTC storage dates. The December slice ends at the last chat,
not at a forced extraction. Rows surviving edits, merges or decay measure
what is still present. Neither row counts nor the fraction of tagged turns
measure recall quality.

### Where quality can improve

A source-to-note spot check included the 27 extractor records created on
13 December UTC. It found useful practical details and future intentions,
a reversed participant possessive, passing behavior labeled as a preference
and a temporary state labeled durable. A conditional shared intention in
the wider sample had a related curiosity cue but no matching plan found
in the checked memory and promise rows. An earlier preference elsewhere
also explained why an apparent omission warrants checking existing records.
These are examples for investigation. No population error rate was estimated.

The [default persona](../../data/persona/aiko_companion.txt) demonstrates
plain tags. The notebook guidance prefers structured, quoted ones. That
difference is worth testing. We do not know that it caused the low rate.
The first experiment should improve **which moments get remembered**,
with no target number of tags. Retain the option to pass. Prefer a single
clear choice in the existing answer over another model call.

## M · What the collector misses or overstates

Start with the [read-only review](../../scripts/review_memory_quality.py),
[participant replay](../../scripts/participant_memory_replay.py),
[admission tests](../../tests/test_claim_fidelity.py) and
[extractor cursor tests](../../tests/test_memory_extractor_watermark.py).
Compare each new claim with earlier equivalents before counting a miss.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN73 | Audit from the conversation forward. | Before running either writer, mark the few details that should affect a future reply, optional memories and details to leave alone. Include a correction, a meaningful first, a repeated known fact and a casual update. Match by meaning after reopen. Count new captures, valid existing coverage, omissions and overclaims separately. |
| CN74 | Preserve a meaningful detail surrounded by ordinary activity. | Embed one change to an ongoing project among several routine gestures. Move it from the start to the end of a full batch. Compare a gesture explicitly described as a first. Check proposal order, admission cap and final rows before blaming the limit. |
| CN75 | Keep the actor, object and owner straight. | Swap “I pinned my badge onto your bag” and “you pinned your badge onto my bag”, then omit the badge owner. Check the stored sentence, participant evidence and later recall. A valid quote cannot excuse an ownership reversal. |
| CN76 | Separate a passing state from a durable pattern. | Compare soreness after one hike with recurring discomfort on steep trails. Pair one playful gesture with a declared recurring habit. Ask days later. Avoid making a passing state current or a one-off into a taste. |
| CN77 | Recover supported meaning when a relative time would go stale. | Compare a clear next-day event, an ambiguous “later” and a lasting preference expressed alongside “today”. Use the source date when warranted, preserve the preference independently and leave ambiguous timing open. Keep the stale-text safeguard. |
| CN78 | Give the last exchange a fair chance. | Put a meaningful correction, an ordinary goodbye or a withdrawn request at the end of a session below the extraction minimum. Switch sessions, restart and resume. Test bounded catch-up through existing work before adding a trigger. No duplicate writes, reprocessing withdrawn text or recurring idle calls. |

## N · Aiko's own decision to remember

Use [the notebook instructions and writer](../../app/core/memory/inline_memory.py),
[tag grammar](../../app/core/services/memory_tags.py) and
[inline tests](../../tests/test_inline_memory_capture.py). Extend the
[naming and ordinary turn replay](../../scripts/naming_credit_replay.py).
Keep scripted tags for parser tests only. Test voluntary use with fresh,
unscripted model answers and no prefilled tag.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN79 | See where a note disappears. | Compare free replies, checked replies, quiet gestures, cancelled turns and an unavailable store. In replay count opportunity, marker, parsed note, admission outcome, deduplication and actual insert by subject. Distinguish silence from a skipped writer. Keep any proposed diagnostics free of text and quotes. |
| CN80 | Give her one clear way to express a decision. | Compare the current combined instructions with a compact explanation and consistent cited examples for both speakers. Hold the model, turn, seed and budget fixed. Score supported notes, false captures, naturalness and leakage. Preserve legacy parsing and user-edited personas. |
| CN81 | Recognize a future consequence without a command. | Compare “I need the steps in writing when we practise”, “remember that for next time” and a one-off request for a written answer. Test whether the durable need survives the first two, with no standing rule from the third. |
| CN82 | Make room for a decision of her own. | After trying two ways of collaborating, let Aiko choose whether she'd use one again. Compare her own clearly expressed stance, mirroring praise and a fictional character's decision. A self note needs her own support. Never give her credit for a practice she has only proposed. |
| CN83 | Preserve both sides of an agreement. | One person asks for a signal before a surprise and Aiko suggests a particular signal. Compare explicit acceptance, a different suggestion and no response. Check whose need, proposal and agreement survive within the two-note budget. |
| CN84 | Keep the important clause without mangling the quotation. | Compare a short reply, a long message with two speakers and a corrected statement in the preceding exchange. Vary punctuation and streaming boundaries. Keep exact source evidence, reject a quote from the wrong speaker and verify no tag reaches speech or chat. |

## O · One reliable memory across both paths

Extend [merge replay](../../scripts/memory_merge_replay.py),
[occasion links](../../scripts/occasion_link_replay.py),
[correction replay](../../scripts/memory_repair_replay.py) and
[topic digests](../../scripts/topic_digest_replay.py). Use separate copies of
the same fictional history for the collector alone, inline alone and both
together. Inspect the later conversation through the normal turn.

| ID | Open investigation | Paired replay and decisive check |
| --- | --- | --- |
| CN85 | Reconcile two accounts of one exchange. | A short inline note and a later paraphrase describe the same request. Compare a later independent repetition with an added exception. Preserve one source of support for the first, the new occasion for the second and the qualifier for the third. |
| CN86 | Improve a provisional note when better evidence arrives. | A legacy tag lacks a quote. The collector later finds an exact source, a partial match or a contradiction. Keep stronger evidence when justified, preserve uncertainty otherwise and check whether duplicate suppression blocks a useful upgrade. |
| CN87 | Preserve the condition on a shared plan. | “We'll visit the market once the ferry reopens” versus “maybe we could” versus “remind me on Friday”. Inspect the plan, promise, curiosity and reminder paths. A cue alone cannot prove a plan. Do not schedule an unrequested reminder or invent a date. |
| CN88 | Let a correction beat an earlier tag. | Change a project deadline before extraction, after extraction, or by editing the original source. After a delayed worker retry and restart, check the active answer, historical wording and dependent concepts. The old note cannot revive itself. |
| CN89 | Learn what a thoughtful gesture meant. | Compare several uneventful goodbyes with one explicit explanation of what made a farewell special. A later cue can carry that meaning without requiring a gesture. A new request for space still takes priority. Inspect whether the reason survived when the actions were already familiar. |
| CN90 | Test whether the notebook earns its place. | Run held-out histories from CN73 in all three configurations. After context eviction ask a direct recall question and separately give a natural opportunity to use the detail. Compare unique helpful memories, unsupported claims, duplicate roots, prompt cost and extra calls. Keep the simpler approach when the added guidance gives no benefit. |

**First decision.** Run CN73 and CN79 before changing prompts. Use CN75 and
CN76 to protect accuracy, CN80 and CN82 to test voluntary capture, then
CN85 and CN90 to measure what survives. A gain in useful recall cannot
excuse a new false agreement, wrong owner, lost correction or leaked note.
Record counts by path with separate results for Aiko's decisions and the
user's statements. Keep ordinary-use validation open after replay.

## Hand-off for later review

Keep a short result beside the relevant ID or link the commit and dated
review here. For a missed opportunity distinguish **never offered**, **offered
and declined**, **selected but lost before delivery**, and **delivered with
the wrong meaning**. Only the last two establish a delivery or interpretation
failure. For the first, inspect eligibility before widening it.

Keep observation separate from these 90. Real frequency of spontaneous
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
