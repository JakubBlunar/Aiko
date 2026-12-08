# What helps Aiko decide to act during a conversation?

In the apartment replay, four words from Aiko, “I could see to…”, preceded
three different outcomes. She might only have offered, the watering could
have failed, or the plant could already be watered. Those words gave the
next reply no way to distinguish the three. The plant's own record did.
The same distinction matters when she offers a game, shares a draft or
considers whether a question is still worth asking.

## What the existing systems contribute

| Decision | Source and finding | Implication |
| --- | --- | --- |
| What does she want to do? | The [wants worker](../../app/core/conversation/wants_ledger_worker.py) turns existing curiosity, goals and pursuits into possible questions, shares and changes of subject. Feeding the ledger needs no inference. A [day intention](../../app/core/world/day_intention.py) can separately identify a particular plant and action. | Keep an opportunity attached to the thing she wanted to do. Sharing a saved revision calls for a different response from asking Robin a question about it. |
| Does it fit this turn? | The [initiative director](../../app/core/conversation/initiative_director.py) already takes account of the current exchange, and [stance](../../app/core/conversation/stance.py) considers how much room an offer should take. The [tool gate](../../app/core/session/tool_pass_gate.py) makes a separate decision about paying for tool selection. An eligible initiative turn in the herb pilot could still skip tool selection. | Try one relevant, reachable action on an eligible turn. Include the choice to keep listening. Measure the extra decision call and the resulting state change. |
| Is this older thought relevant? | [Concept scoring](../../app/core/concepts/concept_surfacing.py) combines context, activation and habituation. The [context budget](../../app/core/session/context_budget_selector.py) limits what reaches the prompt. L90 could find a printing connection when invited, yet a reply invented an occasion when Aiko had personally tried it. [L90 trials](../personality/concepts.md#l90-recognize-a-clue-to-an-older-question-in-a-new-subject) | A high-ranking thought needs its original basis when it crosses into action. An earlier question can inspire trying an idea on her own draft. Only a saved trial establishes that she has tried it. |
| What changed her mind? | The [situation worker](../../app/core/conversation/conversation_situation_worker.py) can bind a diagnostic result to the item checked. With the same prior network memory, testing the original poster changed Aiko's conclusion while testing a different poster left it open. [RS8 replay](../../scripts/preview_hunch_replay.py) | Revise the specific explanation the new observation tests. Give independently supported reasons and personal associations their own evidence. |
| What actually happened? | [Home actions](../../app/core/world/home_actions_mixin.py) can return a receipt for a concrete token. The [turn runner](../../app/core/session/turn_runner.py) sees tool success or failure during the decision pass. The [turn outcome](../../app/core/infra/message_outcomes.py) records generation and message identity. A gesture has a badge, a game has a board and a plant has its watering time. | Read the owning record on a later question. A token can prove an action, a board can prove a move, and a dry plant by itself cannot identify who last watered it. |
| Should she repeat it? | L89 can settle the original curiosity after Robin answers. The next sentence can still introduce a new follow-up. A delivered head pat likewise appeared in the next turn's context, yet one of two samples repeated it after an acknowledgement. [Craft replay](../../scripts/craft_choice_replay.py), [gesture replay](../../scripts/gesture_choice_replay.py) | Score the next reply as well as whether the original cue settled. Compare a fresh invitation with thanks followed by a subject change. A universal cooldown would hide the difference. |

## Cost and rollout

The garden initiative trial exposed roughly 338–391 estimated schema tokens
with one action tool. An eligible quiet turn cost one extra model decision.
Already-watered controls made zero decision calls. In contrast, the shipped
garden status check uses a local lookup on an exact plant reference, the
existing turn-local guidance slot, and a narrower tool list. It adds no
dedicated inference pass. The normal tool gate can still choose inspection.
These are replay measurements and source-path counts. Production cache hit
rates, latency and how often the opportunity arises remain unmeasured.
[Apartment initiative replay](../../scripts/apartment_initiative_replay.py),
[status replay](../../scripts/apartment_action_followup_replay.py)

The nickname trial illustrates a limit of adding more text. Longer tool
instructions at one seed still searched for the literal phrase “Lark nickname”.
Supplying the actual exchange recovered the change to Finch at both seeds,
but one reply then reversed who could call whom. A permanent identity entry
would give that error a longer life. Keep this trial and optional apartment
tool selection out of the default prompt. Keep the existing ordinary-use gates
for concept surfacing, curiosity repetition and invitation frequency.
[J13 evidence](../personality/moments.md#j13-learned-nickname-adoption-and-reciprocity)

## Ranked next work

1. [IM15. Remember where an action stopped](../personality/immersion.md#im15-remember-where-an-action-stopped). A move can succeed before watering fails. Preserve both facts for the next turn.
2. [L92. Try a borrowed idea on her own draft](../personality/concepts.md#l92-try-a-borrowed-idea-on-her-own-draft). Give a useful association somewhere to go besides another question.
3. [IM16. Choose between two uses of the same thing](../personality/immersion.md#im16-choose-between-two-uses-of-the-same-thing). Let her decide what deserves the last available rack clip.
4. [L93. Keep the association when the explanation changes](../personality/concepts.md#l93-keep-the-association-when-the-explanation-changes). Correct what she thinks caused an effect while preserving what she liked about it.

## What landed from the fifteen-item pass

| Work in the [original list](../personality/immersion.md#turn-based-initiative-across-activities) | Commits | Evidence boundary |
| --- | --- | --- |
| 1, 6, 7. Gesture delivery, choice and later turns | `4b5359e8`, `b50abc55`, `c5bceb17`, `8afdde41`, `65766680` | Text and voice callbacks, stored badge, actor, preference changes, renewed invitation and adjacent-turn replay. Physical desktop playback and ordinary pacing remain unmeasured. |
| 2, 3, 7. A practical opportunity in the room and what happened afterward | `d278d612`, `7d0bb88c`, `eac1707a` | Tool availability on a supplied initiative beat stays experimental. Plant-specific completion and garden status handling shipped. |
| 4, 13. Share her work and form a question about it | `46b6bb55`, `8b486291` | Local worker and reply replays with saved revisions, possible future work and topic changes. |
| 5. Initiate a shared activity | `49c446f4` | The chat invitation and actual Together board were exercised separately. |
| 8, 9. Return to a useful association or let an answered question go | `cf3e8ae5`, `d40472f0` | Replayed both sides. Additional prompt wording did not solve unsupported personal anecdotes or all follow-up questions. |
| 10. Reconsider a hunch | `d86c6a4e` | Local reply and situation-worker tests distinguish the original item from a different one. |
| 11. Nickname adoption | `b78a3c4c` | Replay only. Identifying the recipient in one sentence did not ensure consistent use in the next. |
| 12. Keepsake origins and captions | `23493a38`, `00db43ed` | Endpoint, source edits, deletion, restart and search reconciliation. Older captions with unverifiable sources remain available for manual review. |
| 14, 15. Source review and new ideas | This review and the four linked backlog entries | Proposals have paired acceptance cases and named owners. Their behavioral effects have yet to be measured. |
