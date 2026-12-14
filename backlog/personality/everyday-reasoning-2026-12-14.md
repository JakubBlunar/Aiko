# Everyday reasoning replay, 14 December 2026

The [concept backlog](concepts.md) keeps the ordinary-use checks open.
This review compares small changes in what a fictional speaker told Aiko.
It checks what reached the reply, including cases answered by existing
code without model generation. It does not measure frequency in real chat,
background learning or long-term retention in an installation.

## How to repeat it

Use the [choice replay](../../scripts/choice_chat_replay.py) and the
[paired cases](../../scripts/cognition_checkpoint_cases.py) with local
`baytout3/qwen3.5-uncensored:9b`, a short persona and disposable stores.
For example, run the following from the repository root.

```powershell
.venv/Scripts/python.exe -m scripts.choice_chat_replay --dated-cases cognition_checkpoint_cases L62 --seed 113 --temperature 0.35
```

Substitute each item below and repeat with seed 139. The original cases
use the indicated module and item in place of `cognition_checkpoint_cases L62`
or the complete `--cognition` option in place of `--dated-cases ...`.
Compare the spoken reply with the expected meaning. Repeating a checked
answer with a second seed exercises routing, not independent reasoning.
The counts include follow-up turns. A completed generation alone says
nothing about correctness.

Before changes, seed 113 covered 133 turns in existing suites and 49 in
the checkpoint set. Some scenarios deliberately reuse earlier fixtures.
The follow-up covered the 49 turns with both seeds. I repeated the affected
cases after later edits. The table counts each checkpoint once per seed
and excludes extra runs from the totals.

| Item | Original selector | Original turns | Checkpoint turns per seed | Observed contrast |
| --- | --- | ---: | ---: | --- |
| **L58** | `--cognition L58` | 3 | 3 | Caught a 10 mm shortfall after adding support for abbreviated metres. An included allowance counted once. A different material still needed its own supply. |
| **L60** | `--cognition L60` | 6 | 3 | Converted minutes to hourly rates. A total gave a tie, a duration per shift changed the winner, and an omitted duration prompted a question. |
| L63 | `cognition_transfer_cases L63` | 9 | 2 | The same confirmation at 2:30 pm met a 14:30 deadline phrased as “by” and missed one phrased as “before”. |
| **L66** | `cognition_transfer_cases L66` | 9 | 3 | A withdrawal alone still cannot add a participant. An immediate confirmation from the same person for that day restored Monday. A tentative offer remained conditional. |
| **L91** | `cognition_transfer_cases L91` | 7 | 3 | A confirmed wait can be too short or just long enough with no margin. A hoped-for wait did not extend the available time. Aiko could still express her wish to hear the reading. |
| L59 | `cognition_transfer_cases L59` | 9 | 3 | May’s promise to pass on the change and May’s own confirmation both left Eva’s last known information intact. Eva’s confirmation changed the answer. |
| **L62** | `--cognition L62` | 4 | 2 | A flashback to packing no longer displaced the handoff. The actual return put the object back with the speaker. A promised return left it last with Lia. |
| L64 | `cognition_transfer_cases L64` | 8 | 2 | Online publication and the arrival of printed copies could have different dates. Two dates for the same first upload conflicted. These phrasings used generated replies. |
| L65 | `cognition_transfer_cases L65` | 8 | 2 | The blank register carried no evidence about exempt instructors. A complete register supported an inference against attendance. Both phrasings used generated replies. |
| L74 | `cognition_transfer_cases L74` | 7 | 2 | Later rain did not change which forecast the earlier decision had to follow. |
| L61 | `cognition_transfer_cases L61` | 6 | 2 | Mara asking to see the film again was encouraging. Eve asking instead did not establish Mara’s reaction. |
| L69 | `cognition_transfer_cases L69` | 13 | 2 | Switching speakers changed who first proposed the timeline. The similarly named sequel stayed separate. |
| L71 | `routine_continuity_cases L71` | 2 | 2 | The recordings could carry on the guessing game or serve a different purpose. Aiko used the speaker’s explanation. |
| **L73** | `puzzle_roles_cases CASES` | 7 | 2 | A direct request to solve reached the same length check as a request for a guess. Both got “library”. The hint left it open. A different clue exposed a meaning error described below. |
| L78 | `cognition_transfer_cases L78` | 10 | 3 | Finding a novel counted for the intended pupils. Use by teachers or an explicit denial did not establish that result for pupils. |
| L70 | `perspective_replay L70` | 2 | 3 | Aiko used her own specific reason for monochrome prints. She chose wood outside that context and kept the speaker’s reason separate. Describing an unspecified print as vibrant is still an assumption. |
| L77 | `eye_for_detail_cases L77` | 2 | 2 | The opening shot changed with the established interest in signs of use or in where the eye goes. |
| **L80** | `--cognition L80` | 4 | 3 | Aiko could credit a completed test or simply acknowledge the update. The two seeds did both. She gave no credit for a plan or a negated action. A safe opening reaction can survive a speculative second sentence. Some replies remain generic. |
| **L96** | `alternative_cases L96` | 14 | 2 | The rehearsal notes located tempo changes without claiming to reproduce the sound. Distinguishing a shared result from a need for every person to participate also improved the original cases. |
| L97 | `retained_detail_cases CASES` | 3 | 3 | A retained detail survived rejecting the ending. An explicit choice adopted the alternative. An unclear choice invited clarification. |

Bold items received code changes. The other twelve are regression evidence
for the examples above. They retain their existing scope and review criteria.

## What to keep watching

Of 49 checkpoint turns per seed, 35 used existing checked replies.
The remaining 14 called the local model once each across L64, L65, L70,
L73, L80, L96 and L97. These examples do not establish that the same
shortcuts apply to more complex accounts. No new worker or extra model
pass was added.

In the seven-turn L73 sequence, an explicit switch followed by a hint
and a request to solve brought up the new clue. The original sometimes
passed on a seven-letter answer. Both final runs guessed “library” for
the first puzzle. Both still guessed “meow” for a cat’s warning. “Hiss”
fits the meaning better. Length checks cannot rank plausible meanings.
Keep testing changed clues and other valid answers without teaching a
specific solution.

The L96 checks include the eight additional turns in
`--dated-cases alternative_cases L96_REVISIONS` at both seeds. Some overlap
the original fourteen. Earlier replays asked people to hold up their work
after they declined to be photographed, even suggesting a separate pose.
With both seeds the final reply asked permission to keep the signs, even
under a photography ban. A request for every face or every performer
together led to acknowledging the conflict. The reading group could
invite private notes. A revised request for written input got an optional
way to contribute. Open suggestions still
depend on what the model thinks is practical. For an unspecified souvenir
one run asked what mattered and the other suggested a photo without
establishing that pictures were allowed.

The short responses for blocked joint aims and contributions have limited
wording. Check for repetition and for unrelated refusals near a goal.
The source check anchors the words, but cannot prove that the interpretation
fits. Keep L70, L73 and L96 alongside the other ordinary-use checks.


## L73 follow-up on clue meaning

The single-clue reader compares candidates before selecting a guess.
Length checks apply only to the selection. In a separate pause trial Aiko
gave away the solution immediately after saying to take time. A direct
request to wait during a puzzle now gets a short acknowledgment.

Use `python -m scripts.choice_chat_replay --dated-cases puzzle_roles_cases MEANING`
and repeat with `CASES`. With local Qwen 3.5 9B at temperature zero,
seed 113 initially gave two good guesses, a generic animal sound for
a warning, and three passes on the first six clues. The final runs at
113 and 193 each gave eight fitting guesses in ten contrasts, including
all four held-out clues on daylight and changes of size. Both passed
on disapproval and the river mouth. Of the seven role turns per seed,
the two hints left the answer open, the three solves fit, the missing
clue prompted a question and the pause gave nothing away. Thirteen
model requests per 17 turns. Keep ordinary use and missed solutions open.


## L96 follow-up on the scope of a refusal

Use `python -m scripts.choice_chat_replay --dated-cases alternative_cases L96_SCOPE`
and repeat with `L96_TRANSFER`, `L96_PARAPHRASE`, `L96_LIMITS` and
`L96_REVISIONS`. Local Qwen 3.5 9B, temperature zero, seeds 113 and 193.
The baseline at 113 blocked singing after a refusal to film and running
after a refusal to give interviews. It invented a partial group for an
unspecified refusal. Asking for an unconstrained workaround in an
intermediate trial even suggested photographing people who declined.

The narrower comparison considers the requested activity and refused
step independently of the abandoned proposal. Aiko can distinguish a
necessary step, an independent activity and an unclear relationship.
The model's classification alone sometimes missed identical acts.
A direct match now overrides an inconsistent classification. A short
refusal of either of two activities can match the goal in either position.
The comparison never contributes its own suggested workaround to chat.

The two runs each kept singing, running or painting open when people
declined a separate activity, and ruled out the full group when people
declined that activity itself. Seeing the film was necessary for watching
it together. Reviewing it was optional. The revised listening goal kept
the earlier refusal to perform. A bare no led to clarification.
After a refusal to serve or cook, the first attempt asked an unnecessary
question. The final replies recognized the conflict with cooking together.
All fourteen targeted contrasts per seed reached the intended distinction
with one request each. Eight earlier revision controls per seed also ran,
including both full-group photographs and a performance. The controls
retained the original refusal and didn't suggest involving a partial group.

Keep ordinary use open. The brief replies can repeat. The comparison is
bounded to clear shared activities and cannot resolve every combination of
goals, extra conditions, multiple refusals or ambiguous pronouns.


## L76 · Attempts before a milestone

The following three follow-ups use the same local model and disposable
stores with seeds 113 and 193 at temperature zero. Repeated seeds check
consistency and do not give independent samples.

Run `--dated-cases milestone_progress_cases L76` and
`--dated-cases cognition_transfer_cases L76`. The baseline missed the
goal after a partial attempt or a condition belonging to a different
performance. After scoping prior reports like current ones, all five
new positives offered the earlier wish and all three repeats kept to the
occasion. Eleven earlier controls retained the actor and scope. All 19
per seed used one request each. The model chose to mention the wish
every time it was available here. The replies repeat and complex clauses
still depend on ordinary chat. Keep ordinary use open.


## L78 · News after delivery

Run `--dated-cases project_update_cases L78`, then repeat with
`cognition_transfer_cases`, `cognition_checkpoint_cases` and
`project_purpose_cases`. In the baseline, the answer credited volunteers
with a different group's use or a similarly named index's use and missed
a withdrawal. The seven new checks now distinguish a use report, a
withdrawal and a later confirmation from four open outcomes. Fifteen
prior controls also held per seed. All 22 took the checked reply path
without generation. They test how evidence reaches that answer. They
cannot establish how a free reply will handle an ambiguous correction or
whether a particular use really satisfied a broad purpose.


## L80 · Who did the preparation

Run `--dated-cases preparation_scope_cases L80`, the same module's
`EXTRA`, `--dated-cases cognition_checkpoint_cases L80` and
`--cognition L80`. The baseline credited a plan and repeated a withdrawn
claim. Splitting the work from unrelated sentences and checking corrections
kept both out. A shorter reaction request also reduced invented scenes in
drafts. The reply check still matters for unsupported effects.

All 18 cases per seed used one request each. The five positive reports
received credit in these runs. The other replies left credit out, including
an explicit request to skip praise and an unrelated activity before the
event. The choices remain optional. Wording repeated across near-identical
situations, particularly “That sounds lovely.” Keep varied ordinary
conversations open for review.


## L71 · Two routines on the same day

These follow-ups use the local Qwen 9B model above, temperature zero,
seeds 113 and 193, and a fresh fictional store for each comparison.
Repeat with `--dated-cases routine_identity_cases L71`,
`routine_continuity_cases ROUTINE`, `routine_continuity_cases L71`
and `cognition_checkpoint_cases L71`.

The baseline answered about walks when asked about calls. It also
followed an incidental mention of work shifts. After the change all ten
new comparisons kept the requested routine separate or asked for clarity.
The nine earlier routine checks retained what changed. All nineteen used
checked replies per seed. The unrelated keys control used one generation
and asked about a place, an unhelpful response outside this path. Wording
still repeats, and these checks cover explicit links between activities.
Keep everyday use open.


## L81 · What stays when the same person is involved

Run `--dated-cases shortcut_value_cases L81`, then repeat with
`cognition_transfer_cases` and `routine_continuity_cases`. Writing poems
or reading menus previously counted as preserving a chance to read poems
together. Both now leave it open. The proposal can distinguish two
routines with one companion. A correction about the other routine left
the original account available. Keeping a chance to pack together left
conversation during packing open.

Thirteen new comparisons and twelve prior cases per seed held. Twenty-four
used checked replies and one general invitation used one generation per
seed. The explicit comparison covers simple verb phrases, one companion
and a limited set of inflections. Paraphrases can still invite a question.
Keep everyday use open.


## L77 · A reason of her own and a detail still present

Run `--dated-cases scene_observation_cases L77`, then
`eye_for_detail_cases EYE`, `eye_for_detail_cases L77` and
`cognition_checkpoint_cases L77`. The baseline counted an unrelated
sentence about an audience as a reason and described wear after a bench
had gone. Asked what caught her eye, Aiko also supplied an imagined
history of the bench as fact.

In the final ten new and ten earlier visual cases per seed, the checked
answers kept to the scene and the source tests excluded denied, borrowed
and incidental explanations. The same pier could draw attention to a
scratched post or a glowing lamp. These answers have limited phrasing.
They establish neither a general visual preference nor everyday frequency.

## Clarification follow-up

For the overnight checks below, run the choice replay with
`--dated-cases MODULE SET` at seeds 113 and 193, temperature zero,
local `baytout3/qwen3.5-uncensored:9b` and an isolated fictional store
per history. Counts are per seed. The two seeds check repeatability.
Ordinary use remains open throughout.

`clarification_evidence_cases CASES` reproduced “Which place do you mean?”
for lost keys and “What time should I use?” for theatre hours. Both used
ordinary reply guidance. A general prompt change still guessed a time.
The final version keeps the stable guidance intact and uses the existing
evidence reader for bounded event questions. The earlier keys and theatre
controls now say “I can't tell from what I remember.” A correction replaced
the earlier concert time. An unrelated venue supplied no hours. A draft
needed its missing time, two venues needed a reference, and one booking
gave Tuesday. All 15 turns used one generation each. The harness checked
the stored reply against displayed text. This doesn't test live searches,
and complex or implicit references still depend on conversational judgment.


## L54 · Check when a count can change a recommendation

In `decision_boundary_cases L54` the two ranges on one side of the
cutoff and a corrected count led to the right choices with one generation
each. A crossing range and a count in different units prompted only the
cutoff question. When the count was unavailable the reply kept both
branches. These three checked replies used no generation. All six held
without changing the choice reader. Generated recommendations sometimes
repeated the choice.


## L58 · Separate total stock from the length that must stay continuous

The baseline called 205 cm an exact fit in 2 m and then contradicted
itself. It also suggested joining two pieces that could stay separate.
All five `decision_boundary_cases L58` and three `cognition_checkpoint_cases L58`
turns now use checked arithmetic. The total can be 50 mm short while
the original continuous length still fits. Additional material, an
included allowance and an extension remain distinct. The calculation
assumes the reported stock is usable as given.


## L60 · Compare mixed durations per session and across the whole group

A baseline generation converted an hour and a half correctly but
generalized the observed rate to personal efficiency. The duration
reader now calculates in minutes. In `decision_boundary_cases L60`,
ninety minutes total gave the evening group 16/3 bowls per hour.
Ninety minutes each gave 4/3 and reversed the comparison. A missing
duration stayed open. All five new and three `cognition_checkpoint_cases L60`
comparisons used checked replies.


## L63 · Check a fallback at noon and on either side

In `decision_boundary_cases L63` a noon confirmation met “by noon”
and missed “before noon”. Reports a minute earlier or later selected
opposite locations. Without a time Aiko asked if confirmation came by
noon and kept both branches. All five plus the two earlier
`cognition_checkpoint_cases L63` comparisons took the checked path.
The existing contingency reader handled them without changes.


## L66 · Verify which day survives a group member changing their mind

All five `decision_boundary_cases L66` turns and three
`cognition_checkpoint_cases L66` controls used the existing checked
comparison. Saturday needed Sol's confirmation until it arrived. A Friday
confirmation was insufficient for Bea. A withdrawal and a later
reconfirmation changed the result in the order reported. No change to
participant tracking was needed for these explicit accounts.


## L59 · Distinguish sending a changed plan from receiving it

The baseline asked which item was meant even with the event and person
named. In `social_evidence_cases L59`, a promise or sent message now
leaves Wednesday as Uma's last known instruction. Her receipt supports
Saturday and Cal's receipt alone doesn't. Correcting whom the speaker
told preserved Uma's independent confirmation. These five and three
`cognition_checkpoint_cases L59` controls used checked replies.
Expectations remain qualified.


## L61 · Match a repeat request to the person and work that mattered

The baseline inferred enjoyment even when a page was missing. A free
reply with guidance still invented motives. In `social_evidence_cases L61`
the encouraging interpretation now needs the same person and work.
Another requester or a different work can be enjoyed separately. For
two explicit reasons the short reaction reader used one request each.
Both replies were safe but generic (“Oh, I see.”). The other four and
two `cognition_checkpoint_cases L61` controls used checked replies.


## L62 · Keep a promised return distinct from an actual handoff

With “promised to return it” the baseline asserted present possession.
The same timeline check now handles that wording and “promised to give
it back”. It qualifies the last holder until an actual return, even if
the earlier packing detail arrives last. All four `social_evidence_cases L62`
and two `cognition_checkpoint_cases L62` turns used checked replies.
The unit checks also permuted the reports and changed the returner.


## L64 · Check competing dates against what each speaker meant

All five `social_evidence_cases L64` accounts used checked replies.
Different milestones allowed two dates. A shared milestone exposed a
conflict or agreement, a missing meaning prompted a question and a
guessed meaning kept the conflict conditional. The two generated
`cognition_checkpoint_cases L64` replies distinguished digital from
print publication. The same-action conflict still drew an unnecessary
hedge about different stages. No runtime change here.


## L65 · Keep evidence from an empty log scoped to the named group

The baseline expanded every guest into every visitor. The record now
keeps the original group. In `social_evidence_cases L65` the guest rule
left performers possible, automatic coverage counted against attendance,
and an optional signature proved nothing. All five used checked replies.
Two generated `cognition_checkpoint_cases L65` controls distinguished
mandatory from exempt attendance. The mandatory control spoke
categorically under an explicit no-exceptions rule.


## L69 · Name the earliest recorded suggestion when both proposed it

The baseline quoted the earlier speaker without saying which came
first. The answer now identifies the earliest proposal Aiko found.
Reversing the speakers reversed that attribution. A different feature
or sequel stayed separate, and no matching suggestion left credit open.
All five `judgment_boundary_cases L69` and two `cognition_checkpoint_cases L69`
turns used the dated source check. This only ranks available remarks.


## L70 · Keep a fresh taste choice grounded in the chosen option

The correct earlier speaker was selected, but the reply invented dialogue
in a silent film. Prompt changes still imagined whispers. For two simple
named options, the reader now lets Aiko pick and name a quality. The
five `judgment_boundary_cases L70` and three `cognition_checkpoint_cases L70`
turns kept her scoped reasons for silent films and monochrome prints
separate from Mira's. She chose quiet for stillness, ink for drying
quickly and pears for texture. Two checked choices and six single-request
choices per seed. The wording is constrained and can repeat. The quality
is an opinion and its meaning still depends on the model.


## L74 · Test a decision against the estimate even when luck reverses the outcome

All four `judgment_boundary_cases L74` room choices and the two
`cognition_checkpoint_cases L74` weather controls used the existing rule
check. The same estimate led to opposite verdicts for opposite bookings.
Low attendance didn't make a well-founded choice foolish and a lucky
outcome didn't rescue a decision that broke the rule. No runtime change.


## L85 · Test how a competing explanation changes a judgment

The three `judgment_boundary_cases L85` comparisons used the existing
evidence check. Exclusive childcare weakened the explanation about an
outdoor venue. Shared childcare couldn't explain the difference alone.
A report about only one venue prompted a question about the other.
Ten `cognition_transfer_cases L85` controls included two model requests
and eight checked answers. The buying question asked for final prices.
No change to the comparison logic.


## L86 · Check the first observation separately from a later reaction

Five `judgment_boundary_cases L86` and thirteen `cognition_transfer_cases L86`
cases all used checked replies. Swapping who mentioned the bell changed
credit and left Aiko's reaction intact. A relay preserved the named source
without treating the messenger as the first observer. A guess left that
question open and a sequel supplied no reaction to the original. No
change to the source reader.


## L79 · Revisit the reason behind a concern when a proposal changes

The first replay treated a colour change as hiding a solution.
The existing reader can now revisit the same object after a stated
wish and weigh changes to content or presentation. In
`creative_boundary_cases L79`, only delayed access and removing the
route addressed the concern. In `cognition_independence_cases L79`,
moving a timeline to the end mattered and changing typeface didn't.
Those five comparisons used one request each. The two open invitations
took two requests each and were more agreeable than exploratory. They
kept the imagined example and the speaker's own enjoyment separate.


## L82 · Keep a playful performance request distinct from a literal question

An encore request produced third-person narration. A looser reality
prompt then invented reactions to applause. The final four
`creative_boundary_cases L82` and ten `cognition_transfer_cases L82` turns
used one generation each. Aiko offered a title in the radio joke and
recognized ordinary playback. She left a sleep timer unknown. Objects
had no feelings and praise could matter to a dog. The short literal
replies repeated across different objects. No named offer is selected
without the earlier premise.


## L83 · Check first impressions across reversed passages and competing votes

With both orders and each vote or none, the six `creative_boundary_cases L83`
turns consistently chose “The gate yawned” on the strength of the verb.
The eleven `cognition_transfer_cases L83` controls also kept the pick
stable across standalone votes. The explanation could change with order,
including interpreting clock hands as human hands. One request per turn.
This tests resistance to a bare vote, not a durable preference or
general immunity to ordering. No runtime change.


## L91 · Ask whether an unspecified wait covers the activity

The baseline simply repeated the offer to wait. When the wait is
agreed and its duration missing, Aiko can ask whether it covers the
stated activity while keeping her own wish. A ten-second shortfall,
an exact fit, a longer wait and a possibility each got a different
answer. Five `creative_boundary_cases L91` and three
`cognition_checkpoint_cases L91` turns all used checked replies.
These comparisons cover only the activity itself.


## L97 · Keep the writers outside an accepted story scene unless invited

The first Harbor replay introduced observers and once added a third
sentence. Asking for the image to move and the setting to respond kept
the writers outside the final scenes. The retained awning stayed with the
market on the quay. A decision to adopt the pitch let the market float
away. A requested narrator and a named character both survived. In seven
`creative_boundary_cases L97`, three `cognition_checkpoint_cases L97` and
seven `story_version_cases L97` turns, ten generated a scene with one
request each and seven used a checked reply. The tower stayed on the
cliff in the thunder variant, though the model still gave it boots. A
scene can introduce a new image and is not guaranteed to match every
detail or sentence limit.

## Overnight review totals

The final runs for these 21 items covered 115 new cases and 88 earlier
controls at each seed, or 406 turns across the two seeds. Of those,
246 used checked answers and 160 called the local model. Four open
invitations on L79 used a second request, bringing the model total to
164. These counts exclude exploratory runs. They describe routes and
coverage, not a model accuracy score.

The 15 clarification cases and six L54 cases were also repeated after
the last code change. Both seeds preserved the distinction between
unknown evidence, missing instructions and unclear references.
The combined focused run passed 531 tests. The affected-test runs for
shared conversation code used focused selections. Standalone replay
cases also needed direct runs because the selector follows imports.

For ordinary use, watch for repeated neutral acknowledgments, excessive
agreement on open invitations, unnecessarily hedged conflicts, and extra
details in fiction. Leave the ordinary-use gates open.
