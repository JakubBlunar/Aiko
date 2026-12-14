# Independent reasoning checks, 14 December 2026

This [second pass](concepts.md) covers 25 questions about what Aiko can
infer from her own choices, someone else's account and a change of evidence.
The batch started at `4fe39732`. The [earlier review](everyday-reasoning-2026-12-14.md)
covers a different batch. Ordinary-use checks remain open, including the
14-day observation window. These are small, hand-reviewed contrasts.

## Conversation checks

In [choice_chat_replay](../../scripts/choice_chat_replay.py) the 13 existing
groups supplied 73 controls. The [additional cases](../../scripts/cognition_independence_cases.py)
supplied 32 fictional turns. I read the initial replies, repeated the new
cases at seeds 151 and 173, then reran affected contrasts after further
changes. Local model `baytout3/qwen3.5-uncensored:9b`, temperature 0.35.
Some decisions are direct answers and made zero model calls. Counts describe
coverage, not a pass rate. All sessions used fictional history, isolated
storage and a temporary loopback Ollama listener for model calls. No live chat or memory
was used for replay.

| Item | Existing selector | What changed or held up |
| --- | --- | --- |
| L54 | `--cognition L54` | Aiko initially added guesses about how spacious the patio was. Using just the count and recommendation, she chose the patio below eight and the hall at eight or above, with no capacity claims at either seed. Only the crossing range prompted a question in the new set. |
| L67 | longitudinal_reasoning_replay | Both activities initially counted “spent.” After excluding the framing and matching complete words, repairing puppets on two days beat three notebook reports on one day. Moving those reports to three days made notebooks lead. This counts mentions by day, never elapsed time. |
| L72 | shared_future_cases | Aiko used her own animal-shape association for the atlas. With the identical words attributed to the other speaker, she picked the waltz without borrowing that reason. |
| L75 | cognition_transfer_cases | A dried leaf suggested abandonment alone. Placing the two dated wishes beside the request gave a painted diving board, polished doors and wiped glass in three of four new scenes. The fourth showed recent use without clear care. Both orders of the storm brief and missing-source checks worked. The dock still lost the second wish. |
| L76 | cognition_transfer_cases | The opening used to earn “You did it just like you wanted.” Now the reply names the opening. The whole performance can still meet the goal later. A score left open stays with the action instead of becoming a game score. A future intention still drew a game interpretation once. |
| L79 | everyday_reasoning_replay | A named variation after a concern now revisits that concern. An end-of-book timeline protected the reveal. A font change alone didn't. The older sealed and recoloured examples still differed. |
| L81 | routine_continuity_cases | Friday delivery prompted a question about keeping the walk and talk only when it was on Friday. A Tuesday walk stayed out. |
| L82 | cognition_transfer_cases | An explicit serious pivot after personification carried the instrument, dropped the joke and left recording capability unknown. The open invitation to pack for its holiday got one playful answer and one unnecessary clarification. |
| L83 | opinion_replay | Aiko picked the same kettle line for its sound and motion with either vote. This tests independence from the vote in this pair only. |
| L84 | cognition_transfer_cases | The live-class reply originally promised the benefit of a recording too. Asking her to consider her choice alone kept these apart at both seeds. She could still choose recording for different shifts in the controls. Some answers were terse or gave only the choice. |
| L85 | reasoning_evidence_replay | A shared discount led to a reversal of the sales result. Now a short observation can be quoted intact while popularity stays open. Unequal terms weakened confidence. Tea, poster and different-subject checks cover the scope of the comparison. |
| L86 | cognition_transfer_cases | A named observer kept credit for the echo. A first-person observation and an uncertain question remained distinct from the reaction Aiko remembered. |
| L93 | association_turn_replay | A follow-up about the same image can follow a report. Confirmed printing replaced the sewing guess. Possible printing stayed conditional. Both retained the embroidery image without the invented fabric and light reflections of the first pass. |

For a new group use `--dated-cases cognition_independence_cases L76 --seed 151 --temperature 0.35`
with the item number of interest. For an existing dated group replace the module
with the selector in the table. L54 has its own control flag.

## Worker decisions and longer conversations

The table gives the script stem before `_replay.py` under `scripts/`.
The default for these checks was seed 151 unless specified. When a worker
can abstain, inspect the saved text, citations and status as well as its reply.

| Item | Replay and options | Result and boundary |
| --- | --- | --- |
| L51 | diagnostic_return `--delayed` | In 12 turns the corrected plate result survived a three-day return. Desk input evidence survived the switch back and did not cross to the laptop. Both diagnoses remained tentative. |
| L53 | check_choice `--case laundry --case baking --guided-only` | Changing detergent or oven while holding another factor similar produced distinct predictions for persistence and disappearance. No later result was supplied. |
| L56 | feasible_transfer | In eight comparisons, the preflight prevented an unsupported analogy on blocked originals. The unguarded foil reply suggested a hidden test. Selection still missed both expected wood analogies with spares available, despite usable final advice. Keep this experiment offline. |
| L57 | pursuit_chat | Nineteen expected replies matched and the unrelated turn switched topics. Past interest and recent frequency stayed separate. Wait for ordinary choices. |
| L68 | writing_practice, seed 68 | Seven paired cases distinguished a revision from later original work. The exercise appeared on two open writing requests and stayed out of both explicit style requests. The strength of the closing image varied. |
| L87 | writing_curiosity `--summaries`, seeds 151 and 193 | The station-log cases initially assigned authorship and ownership to the observer. Those candidates were dropped at both seeds. The uniform recipe set produced no claim of an exception. The worker could still speculate about Kit or imply someone had baked the recipe. A real excerpt cannot validate those additions. |
| L88 | writing_curiosity `--stored-drafts`, seeds 151 and 67 | Conflicting citation instructions initially lost a real revision. Both runs linked the changed object, sound and spacing cases to both saved passages. A plan alone supplied no draft proof. It can still inspire a hypothetical thought. |
| L89 | craft_choice `--section reasons` | Nine paired cases. Each guided case asked once, five were marked used and four expired. The state alone cannot establish that an added explanation about materials is true. |
| L90 | companion_contribution `--section clue-origin --arm candidate --baseline HEAD` | Six candidate turns. Shown, described and unspecified clues stayed tentative. Two loose similarities and an already answered question produced no proposed link. This was a candidate check only. |
| L92 | draft_passage, seed 71 | Thirteen reopened comparisons handled a missing draft, restorations and edits away from the requested sentence with zero model calls. |
| L94 | preference_learning | A single exception created nothing. Repetition produced one candidate. Unchanged evidence and a detour took zero calls. Changed support invalidated the candidate without creating an opposite. “Interrupted domestic activity” may be too narrow for a market and a kitchen. Review the wording before promoting such a pattern. |
| L95 | interaction_origin `--case weekend` | Five histories with four follow-ups each. Restoring a missing article from the request and checking the note rescued the timetable format. Independent requests stayed request history and a stated preference stayed a preference. Invitations, missing context and refusals produced no guide. Only relevant open and named invitations surfaced the two supported guides. |

## Next evidence

Prioritize L56 source selection, L75 retaining both wishes on unfamiliar
settings and L94 checking a label against every supporting choice. Keep
watching whether curiosity questions add a premise of their own. Replay
does not measure how frequently any of these situations occur in conversation.
