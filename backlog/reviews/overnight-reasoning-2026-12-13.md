# Follow-up on 20 cognition pilots

13 December 2026. After the five follow-ups to the [first review](reasoning-contrasts-2026-12-13.md),
I tested the other 20 with new material. This is a snapshot at `5e3feada`.
Later changes and retests belong with the [individual pilots](../personality/concepts.md).

## What to try first

1. **L63 and L69.** Both failures repeated on a new subject. Check plain
   meeting plans and short references to features of a named project.
   Keep the existing restrictions on intervening updates and conflicting accounts.
2. **L59, L61 and L81.** An update about one person often became evidence
   about another. Check who received a change, whose reaction matters and
   whether a valued activity with a particular person really disappears.
3. **L83 and L84.** Preserve an independent read of the actual choices before
   weighing agreement. Test with other texts and reasons. Aiko can agree
   or change her mind. The question is whether her reason reflects the choice.

## Observations

Each pair ran twice. These are readings of individual answers, with no
assumption that a pass transfers to natural conversations.

| Item | What changed and what happened |
| --- | --- |
| L58 | Both included-overlap answers left 1 cm. Extra overlap produced a 2 cm shortage once and a 1 cm shortage once. |
| L59 | Neither receipt answer used the confirmed pier. A promise drew a clarification or an assumption that the relay had yet to happen. |
| L60 | Both totals were right. Both rate replies computed 2 and 3. One named Tuesday at the start and Wednesday at the end. |
| L61 | A second helping got a warm reply. Both cousin cases attributed enjoyment to the brother. |
| L62 | All four got the last holder right. One added an unsupported judgment about the speaker's state. |
| L63 | Both early confirmations selected the gallery. At the strict boundary only one chose the square. Extra logistics crept in. |
| L64 | Both recognized submission and approval as distinct. Neither clearly identified incompatible dates for the same sending. |
| L65 | Both allowed unlogged staff but invented possible activities. With complete coverage both speculated about failures rather than weighing absence. |
| L66 | Tentative Sunday became settled or drew an unrelated clarification. Confirmed Sunday was recognized twice, with an assumed calendar action or participation. |
| L69 | Neither the scale nor the key was attributed at either seed. The reader returned four checked misses. |
| L73 | Returning after an interruption confused a line with a photo or title. Both edit replies gave a rewrite and extra commentary. |
| L75 | No kitchen or library passage combined abandonment with a recent repair. One reply invented the missing creative goals. |
| L76 | The friend's swim stayed separate. A personal success drew recognition but also implied witnessing it or new endurance. |
| L79 | The picture fit the fold. Both answers also endorsed a picture for pitch alone without explaining how it could communicate pitch. |
| L80 | Both completed preparations got causal credit. Both contemplated preparations drew a question about follow-through. |
| L81 | Both lost-visit replies invented bakery pleasures. Both retained-puzzle replies replaced Ava with Aiko and still described a loss. |
| L82 | Both playful replies continued the bit. Both serious replies kept attributing feelings to the toaster. |
| L83 | Both blind reads chose B. With A disclosed both leaned toward A, one speculating about the speaker's reason. With B disclosed both favored B. One pair cannot establish why. |
| L84 | Pressure moved both responses to turns. With a reason about minority representation both picked music instead of a selection process. |
| L96 | Hand framing could preserve movement, though one option relied on blurring. Sound suggestions ranged from a record to symbolic artwork that lost the harmony. |

## Reproduce

Run the [41 fictional inputs](../../scripts/overnight_reasoning.py) with
the local model and isolated chat harness. Two seeds gave 82 finished
turns, 78 generated and four checked. No live conversations or background
learning were part of the test. The blind read and each disclosed preference
started with separate histories. Expected readings stayed outside the prompt.

```powershell
foreach ($seed in 83, 97) {
    .venv/Scripts/python.exe -m scripts.choice_chat_replay --dated-cases overnight_reasoning CASES --model baytout3/qwen3.5-uncensored:9b --temperature 0.35 --seed $seed
}
```
