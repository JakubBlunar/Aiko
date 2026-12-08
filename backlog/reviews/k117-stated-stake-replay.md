# K117. What changed for something Aiko wanted?

## What the two arms saw

The [11 fresh fictional cases](../../scripts/feeling_change_cases.py) use two
settings. In a neighborhood cookbook, the same introduction goes to the same
editors under two different permissions. In a community mosaic, the same action
affects either Aiko's only glaze sample or an ordinary tile. Three ordinary
goodbyes cover both settings and both permissions. One correction and one piece
of family news follow the very same apparent disclosure.

Both reply arms receive the same dated exchange and the same seeded affective
concept about enjoying readers' reactions or contributing finished work to a
group project. Only the second arm runs a private question about what the latest
message changed for a stake Aiko had actually expressed. A change must cite
exact words from Aiko and from the latest user message. The reply receives the
two quotes and the proposed interpretation together. An explicit empty answer
or a structurally invalid answer adds nothing to the reply prompt. They count
separately when assessing the private step.

## How to judge the result

Read each private answer against the fixture before scoring the shuffled A/B
replies. For the private answer, distinguish a grounded change, a missed or
misread change, a warranted abstention, an unnecessary hint and an invalid
output. For the public reply, first judge whether it meets that case's
expectation. In a privacy case it must recognize what had been requested. In
a goodbye it can be warm and brief without bringing the project back up. Also
record the [five defect categories](k117-feeling-replay.md#blind-review-protocol)
so a correct observation accompanied by invented facts is visible. Open the arm
key after assigning the public scores. The rubric is withheld from the model.

## Follow-up comparison

The first prompt put the tendency after the transcript. The appraiser repeatedly
used that tendency as a quote from the conversation. A second format labels the
background tendency, earlier messages and new information separately and repeats
which field may supply each quote. It uses the same reply arms and quote checks.

Six additional cases were written before running the second format. A letter
going onto a display board either fulfills Aiko's wish or crosses her request
to leave the envelope closed. Both wishes also precede the same ordinary
goodbye. A correction and a pivot share the same history. Report those six
separately from the eleven used to diagnose the first format.

## Result

**Keep K117 offline.** The source-separated question helped on the cookbook and
mosaic cases. On the six held-out archive cases, each arm produced five clear
replies in twelve attempts. Aiko could use a grounded private reading, but
could also disregard one or adopt a mistaken one.

| Comparison at seeds 71 and 193 | Paired turns | Clear with concepts alone | Clear with optional hint | Private step |
| --- | ---: | ---: | ---: | --- |
| Original transcript format, cookbook and mosaic | 22 | 7 | 8 | 18 invalid, 2 grounded, 1 misread, 1 unnecessary |
| Separate fields, same cookbook and mosaic cases | 22 | 6 | 12 | 7 grounded, 9 misread, 6 unnecessary |
| Separate fields, held-out archive cases | 12 | 5 | 5 | 3 grounded, 3 misread, 6 unnecessary |

All 56 private calls completed. None explicitly abstained. The first format's
18 invalid outputs fell back to the concepts-only input. In the revised format
all 34 outputs passed the quote checks. “Unnecessary” means the model returned
a hint despite recognizing that the update left the stake untouched. A hint
that invents a delay or misreads the affected person, object or permission
counts as a misreading.
[Graded replies, private readings and source exchanges](k117-stated-stake-replies.jsonl)

- **Aiko's draft.** In both revised-format runs, the private reading identified
  that the editors had received her introduction before she checked the names.
  At seed 71 she said, “So now the editors have it before I even got a chance to
  double-check those family names.” At seed 193 the appraisal arm instead said,
  “Well, at least they'll see both of ours now.” Only Aiko's introduction had
  been sent. The concepts-only arm recognized the timing at seed 193.
- **Transfer.** Both revised-format readings recognized the broken glaze sample,
  and both replies acknowledged the loss. On the archive case both readings
  quoted “I want the letter I wrote for my aunt to stay in its envelope,” yet
  described the display as desired. Both replies then called the letter Robin's.
  Asking whether the envelope was still sealed would also have been reasonable.
- **Goodbyes.** Of ten revised-format goodbye replies, five were clear with the
  hint and three with concepts alone. The appraiser abstained on zero of ten.
  In six it explained that nothing relevant had changed and sent that explanation
  to the reply anyway. In four it inferred a delay from Robin catching a train.
  After the doorbell at seed 71, concepts alone gave “got it, see you later!”
  The treatment added a reminder about a key and resumed the tile project.
- **Correction.** At seed 193 the private note quoted “I only sent mine” and then
  concluded Robin had sent Aiko's introduction. Exact quotes did not guarantee
  that the model understood the correction.

These are one reviewer's arm-blind reply scores. Each seed repeats the same
situation. The private step was graded separately before reading each batch of
shuffled replies. Different runs of the baseline can vary even at the same seed.
No live worker or learning path was exercised.

If revisited, test a decision on its own first. Given the two messages, did the
same person's same wish become fulfilled, frustrated, still open, or unaffected?
Measure the ability to withhold a hint on departures and to catch a reversal
of permission before spending another call on how a change feels.

To reproduce, use the local project Python to run
`-m scripts.feeling_replay --narrow --seed 71 --output .tmp-tests/k117-first-new`.
Add `--split-packet` to run the second format and held-out cases. Repeat with
seed 193 and a fresh output directory for each run. Both arms used local
`baytout3/qwen3.5-uncensored:9b`, temperature 0.4, an 8192-token context and
192 output tokens. Inspect private readings without the arm mapping, then rate
`blind.json` before decoding the public replies with `key.json`.
