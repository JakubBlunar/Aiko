# Independent choices and shared objects

This is the second set of fifteen ideas on 10 December. All trials used
fictional inputs and disposable databases. Local model runs used Qwen 3.5
9B. They measure behavior in supplied situations, not its everyday frequency.

| Idea | First implementation or trial | Evidence still needed |
| --- | --- | --- |
| 1. First impression | Let Aiko give her own lean before hearing the other vote. | Different subjects and implicit invitations. |
| 2. Remember a change | Current exchange plus scoped recall of her own explicit change and reason. | Reasons spread across several archived messages. |
| 3. Notice exceptions | Compare a series with a uniform control. | Avoid treating an unmentioned feature as missing. |
| 4. Leave disagreement open | Reconsider against the stated reason. A demand for agreement can drop out of the private comparison. | Persistence after a longer gap. |
| 5. Revisit assumptions | Compare the prediction with the report. | Results on similar objects still transfer too easily. |
| 6. Personal projects | A completed step can leave an optional direction with an item or drawing revision. | Sustained projects beyond the short journal. |
| 7. Change plans | Choose another direction, release it or do something else. | Natural change and release rates. |
| 8. Cross-activity inspiration | Carry a possible next activity across a restart. | Whether the work itself picks up a meaningful detail. |
| 9. Gifts | A copy of a real drawing can be offered, taken, saved or declined. | Ordinary cadence and more artifact types. |
| 10. Practical initiative | Extra chat opportunity is replay-only. Normal chat and idle tools can offer directly. | Ground the surrounding description before widening the route. |
| 11. Passing preference | Distinguish a choice for this evening from usual taste. | Longer runs with changing preferences. |
| 12. Interrupted thought | Resume her own idea on invitation and follow new news otherwise. | Uninvited returns remain outside this change. |
| 13. Anticipation | A possible future activity can persist without becoming an obligation. | Whether she expresses anticipation on her own. |
| 14. Unsuccessful attempts | An unconfirmed execution informs the next plan in the running worker. | In the trial she sometimes simply retried. No durable strategy is inferred. |
| 15. Discover interests | Three distinct, independently selected completions with alternatives can invite reflection. | A lasting preference needs more than repetition. |

## What changed in replay

- [Handoffs](../../scripts/shared_table_replay.py) reopened seven states. The
  factual answers distinguished taking a cup, drinking 75 ml and finishing
  it, and distinguished an offer from keeping or declining it. These direct
  status answers use the recorded state without generation.
- [Idle planning](../../scripts/autonomy_idle_replay.py) initially tried to
  redraw an existing sketch for a print or gift. After clarifying the payload
  all ten plans at seeds 71 and 97 executed. The earlier directions are
  supplied by the fixture. They do not measure spontaneous idea formation.
- [Gift initiative](../../scripts/gift_initiative_replay.py) produced two real
  offers in ten turns, both after a wish for a copy. See
  [the immersion notes](../personality/immersion.md) for the controls.
- [Opinion trials](../../scripts/independent_thought_replay.py) with the
  `opinions` group distinguished social pressure from a failed visibility
  prediction. In the 13-case run at seed 97 she attributed the entrance test
  to the speaker, allowed a walk alongside a preference for puzzles and
  followed the exciting news. She still generalized a result from a ticket
  stub to a poster and speculated about the acoustics of a second building.
  Alternative prompts asking for both settings did not reliably fix this.
  Recheck with unseen subjects before closing that gap.
