# Aiko backlog and history

This folder owns unfinished work, future plans, reviews and historical rollout
records. Current behavior belongs in [`docs/`](../docs/README.md). An old review
describes its dated baseline; it is not a specification of the latest code.

| Area                                      | Start here                                                                                                                                                                                      |
| ----------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Workflow follow-ups and validation        | [Current workflow backlog](plans/agent-workflows.md)                                                                                                                                            |
| Idle life, context and behavioral history | [Concept and observability proposal](plans/idle-life-context-and-observability.md)                                                                                                              |
| Personality and subsystem work            | [Open index](personality/index.md)                                                                                                                                                              |
| Completed personality work                | [Shipped index](personality/shipped.md)                                                                                                                                                         |
| Broader plugin/job platform design        | [Platform roadmap](personality/plugin-system.md)                                                                                                                                                |
| Ordinary-use quality findings             | [17 November continuity review](reviews/companion-continuity-review-2026-11-17.md), [worker cohort summaries](personality/workers.md#memorytime-quality-ordinary-use-follow-up), [12 November review](reviews/ordinary-use-review-2026-11-12.md) |

## Plans

- [Aiko's 3D animation controller and expressive choices](plans/aiko-3d-animation-controller.md).
  Renderer-specific actions, pose blending, spontaneous behavior and reversible Live2D switching.

- [Overlapping memory groups](plans/typed-memory-groups.md).
  Recall across topics, distinguish retellings from new events and compare experiences.

- [Following an anime from conversation](plans/anime-viewing.md).
  Spoken progress, episode evidence, spoiler boundaries and Aiko's own interpretations.

- [90 cognition, relationship and memory investigations](plans/aiko-cognition-2026-12-15.md).
  Includes 24 relationship checks and 18 on background extraction and Aiko's own notes.

- [Letting Aiko arrange her apartment](plans/apartment-arrangement.md).
  Desk tidying, temporary placement, choosing a home and using boxes.

- [Personal apartment choices and replay results](plans/personal-apartment.md).

- [20 follow-ups on independent choices and conversation](plans/aiko-overnight-2026-12-13-b.md).

- [20-item overnight plan for Aiko, 13 December](plans/aiko-overnight-2026-12-13.md).
  Four groups cover relationship learning, timing and boundaries, reasoning,
  and shared creative work.

- [Product surfaces and the path around them, 11 December](plans/product-surfaces.md).
  First pass: chat, library, trust, boot/turn path (UX/SF/AR). Second pass:
  work, shell, egress, world/together (WK/SH/PR/WD). TTS engines and the
  Live2D rig stay on their existing queues.
- [15-item overnight plan for Aiko, 10 December](plans/aiko-overnight-2026-12-10.md).
- [Independent choices, shared drinks and gifts, 10 December](reviews/independent-choices-2026-12-10.md).

## Reviews

- [What the archive can answer, 17 December](reviews/recall-gaps-2026-12-17.md)
  checks partial recall, missing evidence and delayed questions.

- [Independent thinking and personal continuity, 16 December](reviews/independent-thinking-2026-12-16.md).
  Fifty checks across choices, curiosity, relationships, recall and
  evidence use. The final section prioritizes the remaining gaps.

- [Cognition, conversation and physical expression, 12 December](reviews/companion-interaction-2026-12-12.md)
  covers the L75 follow-up and thirteen proposals using the current avatar.

- Apartment and idle life: [seasonal decorations, containers and gift discovery](plans/seasonal-apartment-and-containers.md).

- Companion quality: [17 November continuity, diary, research and idle-life review](reviews/companion-continuity-review-2026-11-17.md).
- Memory capture: [17 November brain notes, interaction agreements and omissions](reviews/memory-capture-review-2026-11-17.md).
- Workflows: [6 November harness audit](reviews/agent-harness-audit-2026-11-06.md),
  [8 November Hermes comparison](reviews/hermes-harness-review-2026-11-08.md)
- Memory and workers: [producer audit](reviews/memory-producer-audit-2026-11-05.md),
  [boundary audit](reviews/memory-boundary-audit-2026-11-06.md),
  [worker audit](reviews/worker-quality-audit-2026-11-06.md),
  [memory/topic review](reviews/memory-topic-correctness.md),
  [fast-tool audit](reviews/fast-brain-tools-audit-2026-11-06.md),
  [public knowledge, idle curiosity and fact-checking](reviews/public-knowledge-and-curiosity-2026-11-29.md).
- Understanding: [13 December cognition checkpoint](reviews/cognition-2026-12-13.md),
  [belief proposal](reviews/belief-quality-proposal-2026-11-05.md),
  [turn-based initiative and associations](reviews/turn-based-initiative-2026-12-09.md),
  [concept grounding evaluation](reviews/concept-grounding-evaluation.md),
  [strategy/lifecycle review](reviews/strategy-lifecycle-review.md).

- Voice: [voice and worker architecture review](reviews/voice-and-worker-architecture-2026-11-25.md),
  [engine research and audition notebook](reviews/tts-engine-options.md).

## Historical plans and rollouts

- [7 November harness assessment](plans/agent-harness-next-steps-2026-11-07.md)
  and [plugin settings design](plans/plugin-settings-runtime-plan-2026-11-07.md).
- [Concept/pattern rollout](rollouts/concept-pattern-rollout.md),
  [memory grounding rollout](rollouts/memory-grounding-rollout.md),
  [memory quality second pass](rollouts/memory-quality-second-pass.md).

Keep dated evidence and its limitations when recording a review. Track remaining
work in the owning backlog entry; when it ships, update the current subsystem
guide and mark the backlog item accordingly. Avoid a new current-behavior guide
for each implementation pass.
