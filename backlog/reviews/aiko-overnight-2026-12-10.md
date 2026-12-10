# Overnight replay notes · 10 December 2026

[Queue and acceptance criteria](../plans/aiko-overnight-2026-12-10.md).
Fictional local trials on Qwen 3.5 9B, seed 71 unless specified. These are
small contrasts. H7, F11 and ordinary-use pacing still need real conversations.

Restart to pick up the archive, word credit, action status and invitation
changes. No data migration, new scheduled worker or per-turn background
inference. The invitation uses the existing structured reply path, whose
fallback can still require an extra call. No experiment was enabled.

## Remembering the right exchange

- **1 · crowded archive.** With `scripts.archived_report_replay --challenges`,
  asking about the train selected 12 alone. Asking about noise selected
  12 and 13, with both places in chronological order. The repair stayed out.
- **2 · changed reports, active after restart.** Initially “settle on” missed
  everything. With separate subject and version, both seeds 71 and 97 selected
  12 for the first report and 14 for the revision across unrelated news.
  “Closer to 80 cm” survived. Changing a different object left the desk at 95.
  These are explicit recall questions. A pronoun after a long interruption
  still needs a way to identify its referent.
- **3 · weak matches.** Forced the ordinary candidate pool to miss and put
  sources outside the SQL scan. One real wider search per question, one
  candidate without the answer and two with it. Both seeds withheld the
  absent orientation and returned west when restored. Neither repeated an
  assistant guess, deleted answer or other window's orientation. Both also
  quoted an unnecessary frame detail on the positive case. Ordinary news
  made zero wider searches.
- **4 · K116, active after restart.** `scripts.episode_chat_replay --word-finding`,
  seed 53, six passes. Three days later in a fresh chat, a hint and a pause
  each left credit with the speaker. Aiko received credit for her full answer.
  The bounded lookup looks for explicit quoted words and short linked turns.
- **5 · J13, offline.** `scripts.nickname_recall_replay --arm source` reopened
  seven cases. Both directions were identifiable and the withdrawn nickname
  stayed out of the greeting. Stage-only permission was explained correctly
  but leaked into the greeting at home. No standing nickname was learned.

## Independent thought

- **10 · L93, offline.** The sound association retained both source links but
  her later explanation still overstated a tentative cause. See the
  [association review](../personality/concepts.md). A second `--arm split`
  trial at seed 97 separated verified cause, personal enjoyment and the
  other person's response. All four positive concepts used exactly sources
  1 and 2, both neutral cases stored none. The tentative neutral reply still
  invented enjoyment. The first structured trial hit 220 tokens. Only the
  replay budget rose to 360. No change to live concept writes.
- **11 · RS8, offline.** Run `scripts.independent_thought_replay hunch` with
  and without `--pilot`. A different firing still changed her judgment of the
  mug, and she sometimes favored an untested alternative. A separate discarded
  forced-choice trial called seven of eight observations “weaker”, even after
  naming two different people. In the separate `--compare` reasoning probe,
  seed 97, 10 of 12 passed all three field checks. She distinguished the
  other meeting and the other firing but assigned the neighbor's delivery
  failure to the original order. On the confirmed delivery she paraphrased
  the evidence and marked it compatible with both explanations. These checks
  score fields, not the quality of the explanation. Test identity
  across actors, recipients and occasions before letting this revise a belief.
- **15 · IM7, active after restart.** `scripts.shared_game_invitation_replay
  --arm guided`, seeds 71 and 97. Initially she claimed she'd set up the board.
  With the opportunity separated from execution, one model call produced an
  invitation on each seed. One offered play, the other chat or play. A short
  acceptance of one offer and an explicit choice after two both reached the
  correct control. Ambiguous uptake, decline and new gallery news left the
  board alone. All eight cases per seed preserved board and event count in
  chat. Actual clicks tested start, resume and ongoing play. Other phrasings
  and malformed model output can still fall through to ordinary conversation.

## Conversation

Run `scripts.independent_thought_replay` with the group below and compare with
`--pilot`. The latter replaces only the turn's fallback guidance. These are
conversation trials with an earlier question in history, independent of how
the cue scheduler selected it. No change to cue frequency or live prompts.

- **6 · curiosity.** Her next answer recovered the indirect evidence and
  the partial time window verbatim and declined the unreported noise level.
  Immediate conversation still replaced one question with another and
  returned to train seating after celebrating a show. The actual cue in
  `scripts.cue_voice_replay --questions --check uptake` also got all three
  follow-up readings right, but invented cracked glaze in a question. Keep offline.
- **7 · news.** Nine contrasts across three occupations. She followed the
  radio news more closely with guidance, but enlarged a segment into a show
  and treated winning an order as completing it. Keep offline.
- **8 · sharing.** The control asked if Robin wrote a published line. With
  guidance she appreciated its imagery, left the draft alone and offered a
  tighter sentence only when asked. Retest held-out work before rollout.

## What changed for Aiko

- **9 · L92, offline.** `scripts.draft_experiment_replay --controls-only`
  reopened two saved versions, then a single saved version with an offer.
  She identified the changed opening and left the proposal unperformed.
  For an ending-only edit, “no changes were made between them” could sound
  broader than the two openings. Keep the comparison scoped to the passage.
- **12 · K117, offline.** `scripts.feeling_replay --narrow --split-packet`,
  four `invite_*` cases against concepts alone. The extra reading recognized
  privacy where the control celebrated disclosure. Both welcomed the invited
  posting. The reading correctly separated the two invitations on correction,
  yet neither final reply got authorship right. It also introduced a reminder
  into a goodbye the control handled cleanly. No new feelings worker.
- **13 · IM15, active after restart.** `scripts.apartment_action_followup_replay
  --walks --seed 97`. Initially a completed watering became “just checking”.
  Reopened receipts now distinguish a failed walk, an arrival without watering
  and completion. Both arrivals name the bookshelf. All follow-ups made zero
  writes. Only a separate fresh request wrote once. Coverage is limited to
  actions with the relevant receipt and a matching immediate follow-up.
- **14 · IM16, offline.** `scripts.print_choice_replay --ordinary --paired-only`
  reopened two successful choices, a lost race and a proposal withheld from
  execution. Room context alone invented work in all four. Matching the
  recorded effect against the current rack recovered both successful titles,
  but she still supplied motives, claimed the competing print and invented
  a deferred action. The trace is diagnostic only. A durable actor record
  and an independently supported reason would be needed for reliable recall.

## Verification and commits

The combined managed run across 14 focused files passed 279 tests and eight
subtests. One existing Starlette TestClient deprecation warning remains.
Targeted affected-test selections, `npm run lint`, `git diff --check` and
`scripts/check_backlog_links.py` passed. No full-suite or live-user trial.

| Scope | Commits |
| --- | --- |
| Archive and speaker credit | `da8fcb49`, `fde8f7b9` |
| Invitations and action receipts | `d062bf96`, `1557b54b` |
| Associations and reconsideration | `1ccb6018`, `d2e11b8e`, `ce97437b` |
| Conversation, cues and nicknames | `ab0e001b`, `9c5b21f3`, `b2087fd6` |
| Drafts, personal stakes and print choices | `ba6aa618`, `e164e6e6`, `1d8ef66a` |
