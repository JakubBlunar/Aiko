# Aiko overnight plan · 10 December 2026

All 15 items have a first replay pass. See the [results and remaining gaps](../reviews/aiko-overnight-2026-12-10.md).
The first five build on the archive changes in `541f1e78`. Later groups are independent
so an inconclusive experiment need not hold up the rest of the night.

## Remember the right exchange

1. **Find the right occasion in a crowded archive.** Extend
   [archived report replay](../../scripts/archived_report_replay.py) with a
   quiet train, a noisy hotel and an unrelated repair. Ask about the train,
   then ask about noise without naming the place. Check the actual source
   IDs. The specific question should resolve and the broad one should
   distinguish the occasions or ask which one.
2. **Follow a correction across an interruption.** Change a measurement,
   interrupt with unrelated news and ask days later. Contrast a correction
   about the original object with one about a similar object. Check both
   “What did I first say?” and “What did I settle on?” against the original
   dialogue. Keep uncertain estimates uncertain.
3. **Know when a close match is insufficient.** Test the wider search
   against a busy archive containing a related object, an assistant guess,
   a deleted message and no actual answer. Restore one genuine answer as
   the positive control. Record search count, candidate count and how often
   a wrong detail makes it into speech. Check that regular chat skips the
   wider search.
4. **Remember who found the word (K116).** Extend
   [word finding](../../scripts/word_finding_replay.py) beyond recent history.
   Compare Aiko giving a hint, supplying the answer, and waiting while the
   speaker finds it. A later “Who came up with it?” should preserve credit.
5. **Keep a nickname going in the right direction (J13, replay only).**
   Reopen the [actual acceptance](../../scripts/nickname_recall_replay.py)
   and test who can call whom what. Include a stage-only name and a later
   withdrawal. Check both the explanation and the next natural address.

## Make the conversation feel less scripted

6. **Let an answered curiosity end cleanly.** In
   [cue voice replay](../../scripts/cue_voice_replay.py), compare an indirect
   answer, a partial answer and a still-open question. Score the immediate
   reaction separately from later recall. Watch for a replacement question
   that assumes something new or a repeated introduction.
7. **Notice where the excitement went (L89).** Revisit the print-shop
   case with three new occupations. Change whether the earlier detail
   explains the news, is incidental, or remains the point. Check that Aiko
   can connect it when useful without inventing a visit of her own.
8. **Enjoy someone's work without taking over (IM4/L88).** Use
   [writing curiosity](../../scripts/writing_curiosity_replay.py) to compare
   admiring a finished story, sharing a personal draft and inviting an edit.
   Check whose work it is, whether advice fits, and whether Aiko can offer
   an observation of her own without volunteering a rewrite every time.

## Give Aiko room to think

9. **Understand what changed in her own draft (L92).** Reopen real
   [story revisions](../../scripts/draft_experiment_replay.py). Compare an
   unchanged opening with a changed ending, a genuine opening edit and a
   proposed edit. Aiko can prefer either version. Check that she describes
   only the passage she compared and gives no invented motive.
10. **Keep an association after revising a belief (L93, replay first).**
    In [association correction](../../scripts/association_correction_replay.py),
    separate what she enjoyed from what she guessed caused it. Compare a
    correction, a tentative alternative and no evidence of enjoyment.
    Inspect stored dependencies and later answers before considering rollout.
11. **Let a hunch grow weaker without flipping it (RS8).** Extend
    [hunch conversation](../../scripts/hunch_conversation_replay.py) with
    evidence that fits both explanations, evidence that rules one out and
    a clue about a different item. Ask later what she thinks and why.
    Check whether the original uncertainty survives an inconclusive test.
12. **Recognize when something matters to her (K117, offline only).**
    Revisit the [failed letter and goodbye cases](../reviews/k117-stated-stake-replay.md)
    with a fresh private invitation, a welcome public one and a correction
    of authorship. Compare against concepts alone. Score reversed wishes,
    unwarranted reactions and whether ordinary goodbyes pass quietly.

## Give her actions continuity

13. **Remember where an attempt stopped (IM15).** In the
    [apartment follow-up](../../scripts/apartment_action_followup_replay.py),
    compare a failed walk, an arrival followed by a failed task and a
    completed task. Ask why she moved after reopening the room. Check
    destination, known reason, action receipts and zero repeated writes.
14. **Recall a choice she made with limited space (IM16).** Extend
    [print choice](../../scripts/print_choice_replay.py) to a later ordinary
    question without manually supplying the outcome. Compare her own print,
    a clip someone else occupied and a deferred choice. Check the actual
    print and whether a reason was ever recorded.
15. **Offer a shared activity without inventing a plan (IM7).** Run the
    [game invitation](../../scripts/shared_game_invitation_replay.py)
    through an open invitation, “maybe later,” an excited pivot and a fresh
    acceptance. Let Aiko choose whether to offer. Verify that only an
    accepted handoff starts or resumes play and that no phantom moves appear.

## How to run the queue

- Start each item with the current behavior, a positive case and a nearby
  counterexample. Use fictional histories, disposable stores and installed
  loopback models. Run model trials sequentially. Keep the running companion
  and personal data untouched.
- Prefer existing retrieval, worker, tool and reply paths. Check the final
  answer alongside the source, stored state or actual action. For changes
  to a shared path, compare model calls, prompt size and unrelated turns.
- Give each item one focused implementation and a fresh validation pass.
  When evidence is mixed, record the failure and move on with the experiment
  disabled. Keep H7, F11, live pacing and ordinary-use validation open.
- Run focused tests, the affected selection and lint for code changes.
  Update the owning guide and backlog, then commit each coherent item
  separately. Keep a passing baseline when no change is warranted.
- Finish with a morning report covering commits, replay examples, failures,
  remaining questions and which changes need a restart. No live rollout
  of experiments or automated restart.
