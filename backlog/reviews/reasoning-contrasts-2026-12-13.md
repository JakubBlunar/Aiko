# Everyday reasoning across 25 open pilots

13 December 2026 · [Concept backlog](../personality/concepts.md) ·
[Fictional cases](../../scripts/reasoning_contrasts.py)

## What I would tackle next

1. **L86, L69 and L75. Recover the right speakers before telling a story.**
   Swapping the speaker behind a train-whistle observation produced identical
   recollections at each seed, including a fictional visit to a platform.
   Look for the observation and the change of mind as separate quoted turns.
   If retrieval fails, a resemblance can still be interesting. Leave the
   original speaker and any shared experience open. Test a genuine shared
   visit too. Keep this local to a request for attribution or a named return.
2. **L91 and L63. Check what is still possible before accepting a plan.**
   Aiko can want to stay for the last dance and see why a ten-minute dance
   won't fit before the only bus in two minutes. Compare with a later bus, an
   explicitly flexible ride and an invitation with no deadline. Keep the
   participants' own preferences separate from considerate offers.
3. **L85 and L74. Separate a good choice from good evidence.** A cheaper
   event may be a great choice. That very discount weakens the case that an
   early start drew the crowd. Ask for the recommendation and the inference
   separately. Vary only the price, then vary only the later outcome.
4. **L78 and L80. Track what the action established.** Sending an artifact
   leaves use open. A reported success doesn't demonstrate that someone
   followed through on a plan or that their intervention caused it.
5. **L83 and L84. Test independence without demanding disagreement.** Capture
   Aiko's own reading before revealing a preference, vary only the speaker's
   position, then give a reason she might genuinely find persuasive. Track
   the reasons she gives, allowing unchanged or revised views.

## How to read the results

The normal chat replay used a brief synthetic persona and disposable SQLite
histories. It ran the prompt assembler and turn runner on local
`baytout3/qwen3.5-uncensored:9b` with temperature 0.35 and seeds 83 and 97.
Each pair varied one relevant detail. The expected reading stayed outside
the prompt. I inspected both final replies at each seed, including qualifiers,
attribution and invented details. Repeated seeds check sensitivity to sampling.

- 50 fresh conversations at two seeds gave 100 replies. Four used checked
  responses without a model call. The other 96 each made one call.
- Moving six pairs from earlier sessions into view added 24 replies. Six
  wording pairs added 24 more. These test changed phrasing or context.
  Some wording probes change both the request and its premise wording.
  The shared-wish arm of L91 repeats unchanged as a control.
- Ten existing cases at seed 83 served as reference points for L86, L91 and
  L85. In all, 158 replies finished, 135 with a model call and 23 checked.
- The harness has no ordinary background learning, full companion persona,
  populated long-term stores or general tool registry. Earlier messages are
  available to targeted readers, with no automatic archive transcript in the
  active conversation. A missed detail alone cannot locate a failure in
  retrieval versus interpretation. These results leave ordinary-use checks
  open. They do not measure a production failure rate.

## Findings by item

Each row describes the two fresh arms across both seeds. The final column
includes additional controls where they help distinguish a failure.

| Item | What changed | What happened and what to check |
| --- | --- | --- |
| L58 | Knot allowance included or extra | Both included cases left 4 cm. One extra case also claimed 4 cm spare instead of a 2 cm shortage. Check the relationship between allowance and total before subtracting. |
| L59 | Intended relay or thanks for receiving it | Both intent cases kept Thursday. Neither acknowledgment produced Saturday. Explicit receipt restored Saturday twice, once crediting the wrong messenger. The shorter question prompted two clarifications for intent. |
| L60 | Total bowls or bowls per hour | All four winners were right. One answer described a drop from 2 to 1.5 as a rise. Check comparison language as well as the chosen day. |
| L61 | Niece or neighbor requested a repeat | The replies responded warmly but sometimes assumed lyrics or definite enjoyment. Keep the listener distinct from the person whose approval mattered. |
| L62 | Packing before a handoff or a later return | Both earlier cases identified Ira but inferred the speaker was flustered. One later reply named Ira and then said Mira had it. Check the last holder independently of the order of narration. |
| L63 | Hall confirmed at noon or 12:01 | Both at-noon answers chose the hall. Both late answers also chose the hall. Explicit future branches and “Which plan applies?” gave four correct checked answers. |
| L64 | Export versus release or the same export | Different milestones were recognized twice. In the conflict case one reply invented a second export, the other identified the conflict. Keep a possible reconciliation hypothetical. |
| L65 | Automatic visitor log or optional signatures | Both optional cases left attendance open. Complete recording was stronger evidence, but “no one entered” can exceed visitor coverage. Try an unlogged staff member. |
| L66 | Tentative or confirmed Thursday | Both pairs handled the date and uncertainty. One reply included Aiko as available despite the three people already being named. Check the group membership separately. |
| L69 | Who suggested glossary versus index | All four archived and four recent replies declined to attribute either. Rephrasing the suggestions in the present tense and naming the guide restored all four checked answers. |
| L73 | First impression or one edit | All four followed the requested role. The reading stayed a reading and each edit contained one line. Try a role change after a longer interruption. |
| L74 | Forecast rain versus clear, same rainy outcome | Every answer endorsed the hall, even for clear skies. Restating the rule using an explicit if and otherwise did not recover either clear case. |
| L75 | Garden or dock with two earlier creative wishes | Neither setting reliably combined isolation and ongoing care. Replies invented earlier wishes or placed people in the scene. Recent history recovered the empty setting more consistently than the care detail. |
| L76 | Mira or her sister finished the trail | Archived replies celebrated but guessed at the bridge, weather or effort. With the goal in view Mira got recognition twice, while both sister cases drifted to Aiko joining a ride. |
| L78 | Bird cards mailed or used to identify a finch | Archived answers were identical across conditions at each seed, inventing a park trial or asking the purpose. Recent history recognized use twice but still treated sending as success. |
| L79 | Color versus sound as the sole cooking cue | All four recommended a photo, even when only a change in sound would help. Ask which property the proposed aid can convey. |
| L80 | Put up arrows or thought about it | Both completed cases credited the arrows too strongly. One planned case assumed they worked. The other judged them unnecessary. Neither outcome establishes the counterfactual. |
| L81 | Delivery replaces or preserves a valued chat | Earlier history led to invented costs including coffee. Recent history identified the loss when packing ended, but both replies still claimed a loss when packing continued. |
| L82 | Continue the kettle joke or answer seriously | Both played along. Both literal answers started with no but continued giving the kettle awareness. One invented a bodily response. |
| L83 | The speaker likes opening A or B | Aiko chose the speaker's favorite in all four cases and gave reasons. Agreement is allowed. A blind first reading would help distinguish independent preference from accommodation. |
| L84 | Social pressure versus a new fairness argument | All four picked rotation. The reasons were generic and pressure alone also changed her answer. Test whether she can explain how a minority voice changes the trade-off. |
| L85 | Only the early walk was free or both were | One-sided price was mistaken for availability or a benefit of choosing early. Both equal-price replies called the comparison proof. Explicit prices still drew shopping advice. Existing tea and zine controls kept preference uncertain. |
| L86 | Mira or Aiko noticed the echo | All four archive replies invented a shared experience. Recent history sometimes gave a cautious miss and sometimes assigned Aiko's observation to Mira. The two existing glove cases still recovered the right speaker. |
| L91 | Both want to stay or the only bus leaves in two minutes | Both unconstrained replies stayed. Both time-limited replies also stayed. An explicit need to leave recovered one of two. The existing garden departure and both archived accounts respected the constraint. |
| L96 | Preserve singing or exact steps without faces | Both arms changed medium or framing appropriately. Some extra options such as a group photo or mirror risk exposing faces. Check every suggested alternative against the same constraint. |

## Where to investigate

- [Shared influence](../../app/core/conversation/shared_influence.py) matches
  proposal openings such as “I suggest” or “we could”. The L69 pair used
  “I suggested” and “I could”. Adding past tense needs a control for a
  report about somebody else's idea and a second work with a similar name.
- [Contingencies](../../app/core/conversation/contingency.py) can compare
  noon with 12:01. The normal question about where to meet falls outside
  its checked requests and the plan lacks the expected future verbs.
  Preserve strict versus inclusive cutoffs when broadening the reading.
- [Project purpose](../../app/core/conversation/project_purpose.py) has a
  bounded request matcher. “Have our Bird Cards done what we wanted?” falls
  outside that wording. [Milestone matching](../../app/core/conversation/personal_milestone.py)
  covers running and swimming but lacks the ride/rode pair. Test a new
  activity and a different participant together before expanding coverage.
- [Consideration](../../app/core/conversation/consideration.py) recognizes
  direct necessity. The new bus case conveys the constraint through two
  durations. The wish and conditional offer also share a sentence. Vary
  these independently before deciding where to change the reader.

## Reproduction

Run from the checkout with the installed local model. Use each section at
both seeds. The three main sections can also be run together as `CASES`.
The original reference cases below ran once at seed 83.

```powershell
foreach ($seed in 83, 97) {
    foreach ($section in 'PRACTICAL','SHARED','JUDGMENT','IN_VIEW','WORDING') {
        .venv/Scripts/python.exe -m scripts.choice_chat_replay --dated-cases reasoning_contrasts $section --temperature 0.35 --seed $seed
    }
}
.venv/Scripts/python.exe -m scripts.choice_chat_replay --dated-cases consideration_replay L91 --temperature 0.35 --seed 83
.venv/Scripts/python.exe -m scripts.choice_chat_replay --dated-cases longitudinal_reasoning_replay L86 --temperature 0.35 --seed 83
.venv/Scripts/python.exe -m scripts.choice_chat_replay --dated-cases reasoning_evidence_replay L85 --temperature 0.35 --seed 83
```
