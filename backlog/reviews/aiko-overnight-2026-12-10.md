# Overnight replay notes · 10 December 2026

[Queue and acceptance criteria](../plans/aiko-overnight-2026-12-10.md).
Fictional local trials on Qwen 3.5 9B, seed 71 unless specified. These are
small contrasts. H7, F11 and ordinary-use pacing still need real conversations.

## Independent thought

- **10 · L93, offline.** The sound association retained both source links but
  her later explanation still overstated a tentative cause. See the
  [association review](../personality/concepts.md). No change to concept writes.
- **11 · RS8, offline.** Run `scripts.independent_thought_replay hunch` with
  and without `--pilot`. A different firing still changed her judgment of the
  mug, and she sometimes favored an untested alternative. A separate discarded
  forced-choice trial called seven of eight observations “weaker”, even after
  naming two different people. Keep the fixtures. Next test whether she can
  explain which observation would distinguish the two accounts before updating.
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
  returned to train seating after celebrating a show. Keep offline.
- **7 · news.** Nine contrasts across three occupations. She followed the
  radio news more closely with guidance, but enlarged a segment into a show
  and treated winning an order as completing it. Keep offline.
- **8 · sharing.** The control asked if Robin wrote a published line. With
  guidance she appreciated its imagery, left the draft alone and offered a
  tighter sentence only when asked. Retest held-out work before rollout.
