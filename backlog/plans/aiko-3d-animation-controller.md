# Aiko's animation controller and expressive choices

First pass implemented on 17 December 2026. Live2D remains the default. See the [earlier baseline](../reviews/aiko-3d-readiness.md), [runtime guide](../../web/src/live2d/README.md#renderer-lifecycle) and [isolated motion lab](../../tools/rig-studio/animation-lab/README.md). The design below includes longer-term work beyond the first pass.

## First-pass verification

- The application can load the local Blender motion study on the existing Alexia profile. The controller reads avatar, mood, sleep, voice, world and Live inputs from the app stores. It uses its own clock, pose routing, masked skeletal mixer, facial layers and WebGL2 renderer. Cubism stays available. The private file stays on the device.
- A versioned, connection-scoped list adds wave, chin support and posture changes to the common capabilities when each is available. The server filters IDs and rejects older revisions. Chat and Live retain their existing admission paths. Fake WebSocket and policy clients verified two-display arbitration, stale and unavailable choices, tag stripping, fallback, and permitted movement dispatch.
- The private rig test sampled 864 frames plus the starting pose at 24 fps. The evaluated upper arm and forearm segments stayed within 4 mm of rest length on both sides. This catches the stretch found during the first wave and support renders. It does not measure skin penetration.
- A disposable headless Chrome profile loaded the React component from a read-only Docker viewer. Exercises covered 16 expression aliases, 22 timed overlays and gestures, 28 affect labels, all four installed motion names and all six posture routes. These are binding and state checks with representative visual inspection. They do not measure pixel-level equivalence. Nervousness uses sweat, the default cloth track uses gentle body sway, and the model has its own ear, tail and hair movement.
- The combined scenario layered speech, a nod and a wink while seated, started crossing legs, switched to Live2D and returned to 3D. Speech and reaction remained current without replaying the old motion or wink. Separate cases covered hiding, file import while covered, a narrow viewport, IndexedDB restore, context loss, retry and persisted Live2D. A real stdio MCP client discovered three tools and captured the layered wave and blush.
- Lint, standalone lab type checking, production Vite build, 315 focused web tests, 61 related web tests, 15 Rig Studio tests, the separate atlas comparison, 280 focused Python checks and 416 selected Python checks passed. The test selections overlap. The Python selector reached 661 files through the shared server and prompt assembler, so execution was restricted to the avatar, policy, prompt, gesture and transport areas. All backend checks used managed temporary stores.
- Remaining work includes an authored book and grip, eye rubbing, improved hand contact, full action-result feedback, deduplication across reconnects and detailed device profiling. A renderer switch ends transient actions. A new 3D controller resolves its base from the world or current pose lock. The lab uses synthetic store events. Live model decision quality, an actual paired phone, the packaged desktop app and production rollout remain unverified.

## What success looks like

Aiko can decide to rest her chin on her hand while thinking. She can tell when neither hand is free. If she starts talking, her mouth still moves. If she needs the supporting hand, she lifts her head before moving it away. In Live2D she can convey thoughtfulness with gaze and posture, without claiming she performed the hand action. Silence and stillness are valid choices.

**First proof** — In the isolated playground, seat the 3D model, play a spoken reply with a nod and a wink, then change to cross-legged while speech continues. Switch to Live2D mid-transition and back. Verify that her expression and speech remain current, the nod and wink do not replay, and the next action menu changes with the active model. Add one hand-to-chin action without touching Live2D code. This proves independence before building a library of gestures.

## Where the current design constrains her

| Current path | Change to make |
| --- | --- |
| [Chat providers](../../app/core/session/inner_life_part1.py) enumerate the installed model's file stems. [Prompt helpers](../../app/core/session/prompt_support.py) intersect those with hand-written descriptions. | Derive named choices and short descriptions from the selected model's validated action catalogue. A new approved action needs no new prompt branch. |
| [Live capabilities](../../app/core/live/capabilities.py) expose four broad flags. The [resolver](../../app/core/live/resolver.py) already describes attention, posture, breathing, intensity, interruption and timing. | Extend that plan with an optional expressive action. Keep the existing policy, admission and sleep rules. Do not introduce a second agent that decides what Aiko is doing. |
| [TurnRunner](../../app/core/session/turn_runner.py) forwards stage directions. [Avatar dispatch](../../app/core/session/avatar_mixin.py) resolves a motion to group and index before broadcast. A 3D-only name can disappear here. | Validate the semantic request before looking up any renderer asset. Resolve groups and indices only for clients using the 2D path. |
| [StoreBridge](../../web/src/live2d/StoreBridge.ts) targets AvatarEngine. [The study adapter](../../web/src/live2d/SkeletalAvatarAdapter.ts) consumes Live2D parameters. | Extract a typed store snapshot and event interface. Keep the 12 channels in Live2D. Use the adapter and existing channel traces as regression fixtures. The 3D controller consumes the shared inputs directly. |
| The private viewer combines asset loading, pose samples, corrections, motion, controls and WebGL drawing. | Separate a TypeScript pose evaluator from the WebGL renderer and the studio UI. Reuse the working assets and authored motion. The application loads a versioned private bundle. |

## Ownership and data flow

1. **Shared state** describes the person and situation. Keep mood, vitality, reaction, activity, posture, held objects, attention, speech, sleep, outfit and relationship constraints in their existing owners. Preserve the difference between a world fact, a requested visual and a completed movement.
2. **Choice** belongs to the current chat turn, Live policy or existing idle-life decision. Both chat and Live can request an exact action or leave the physical interpretation open. Example — excitement is a feeling, a wave is a deliberate action, and a slight shoulder lift is a renderer choice.
3. **Dispatch** checks capability, permissions, current context, expiry and duplication. Send a shared request with action ID, source, event ID, session generation, capability revision, priority, intensity and remaining lifetime. Include a validated target reference only when needed. Sustained state travels in snapshots. Momentary actions travel as events.
4. **Each renderer** interprets the same request independently. Live2D resolves expressions, gestures and Cubism motions. The 3D controller selects a variation, plans entry and exit, manages contacts and evaluates the pose each frame. Share the event clock, visibility policy and state inputs. Each engine owns its assets, layers, timing curves and expressive vocabulary.
5. **Feedback** distinguishes requested, started, completed, interrupted, expired and unavailable. Record the actual action or fallback and a bounded reason. Aiko can answer a follow-up about a recent deliberate gesture using the primary display's short-lived result. Never infer that a user saw it. Keep frame data, inferred reactions and automatic idle choices out of persistent memory.

## How Aiko learns what she can do

Maintain one trusted action definition per meaning, with independent bindings per model and version. Keep implementation details private. A renderer may add a unique action without a corresponding entry for the other renderer.

| Field | Example for a proposed action |
| --- | --- |
| Stable ID and meaning | `rest_chin` — gently support the chin with one hand while considering something |
| Who can choose | Chat, Live and local idle variation while already thinking |
| Required support | Tracked chin target, reachable relaxed arm and one free hand. An elbow support must exist for the desk variant. |
| Compatible states | Seated or cross-legged, awake, no conflicting hand contact. Mirror only if the alternate side is authored and tested. |
| Playback | Reach, settle, hold, lift head, release. Reserve one arm and share limited head rotation with gaze. |
| Interruption | Release on posture change, hand reuse or sleep. Defer a low-priority request until safe only if still timely. |
| Live2D binding | No exact binding. A generic thinking cue may use gaze and a slight tilt. |
| 3D binding | Private clip IDs, masks, contact markers, solver targets, joint limits and variations. |

Calculate availability in three steps.

- **Supported** — intersect the trusted model catalogue with assets and runtime features that loaded successfully. Validate rig version, tracks, face controls, dependencies and fallbacks at load time. Reject unknown action names, unsafe target types and cyclic fallbacks.
- **Available now** — filter by posture, seat, prop, free hands, outfit, reach, sleep, privacy, user preferences and current reservations. Return a reason for a temporary block. A missing seat and an occupied hand are different conditions. Recheck at playback because the situation can change during generation.
- **Offered now** — supply a compact, relevant menu in plain language. Always consider explicit user requests, then current activity and affect. Include a way to do nothing. When asked what she can do, query the full supported list and distinguish temporary limits. The model never needs bone names, raw client text or filenames.

For example, seated with an open book held in both hands, Aiko might see “You can glance up, smile, nod, or keep reading. Both hands hold the book.” After she puts it down, the next menu can include `rest_chin`. On Live2D the same state offers only available gaze, expression and motion choices. An exact request for an unavailable action must not be reported as completed. A lower-fidelity interpretation is appropriate for an open-ended emotional cue.

### Chat, Live and autonomous behavior

- Keep the existing `[[motion:rest_chin]]` syntax for voluntary actions. Continue accepting reaction, overlay, outfit and touch markers. Keep stable grammar in T0 and replace incompatible static lists when using the new catalogue. Put the changing menu in a registered T6 block in [PromptAssembler](../../app/core/session/prompt_assembler.py). Treat a menu that suggests a subject as a stance offer in [stance.py](../../app/core/conversation/stance.py). A capability-only list offers no conversational subject. Check split streaming tags, invalid names, silence and cancellation through [response text processing](../../app/core/services/response_text_service.py), TTS and history.
- Give Live policy the same filtered choices in [its prompt](../../app/core/live/prompt.py). Extend the [proposal schema and argument allowlist](../../app/core/live/proposal.py) for eligible nonverbal intents only. Carry the accepted ID through controller, admission, resolver and [Live session updates](../../app/core/session/live_mode_mixin.py), including deduplication signatures, cancellation and generation checks. Preserve floor control, privacy, timing and attention rules. No action implies permission to speak.
- Existing idle life selects meaningful activities even without chat. Let the local controller choose small variations within that activity, including remaining still. Use a seeded choice for tests, recent variation history and interruptible holds. Avoid a fixed gesture cadence or a model call per frame. A durable activity or posture change goes through the world owner. Folding the legs while already seated may remain a visual variation.
- Leave touch consent, cooldowns, relationship gates, gesture badges and history under the existing touch path. A generic motion cannot stand in for an authorized hug. A rendered book, page turn or reading loop cannot create an item, advance reading progress or imply knowledge of a page.

## Native 3D blending

Proposed home — `web/src/avatar/` for shared contracts and selection, `web/src/avatar/threeD/` for the controller, evaluator and renderer. Keep Live2D in its existing directory. Blender remains the authoring tool. Start with the existing WebGL2 skinning path and measure it before choosing any replacement library.

**Prepare the assets.** Export rest transforms, parent indices, local joint and root tracks, facial controls, masks, phase markers, contact targets, prop sockets and garment corrections. Validate time units, axes, handedness and rig compatibility. The study's sampled skinning palettes are already transformed for drawing. Recover or export parent-local animation tracks before blending. Reconstruct the original standing, chair and crossed poses and compare world-space joints and silhouettes before adding behavior.

**Evaluate in a fixed order on a monotonic clock.**

| Pass | Rule |
| --- | --- |
| 1. Base and transitions | One root and pelvis owner. Start from the evaluated pose. Use the authored sit, tuck, unfold and rise routes. Stand to crossed passes through seated. Track support feet, seat contact and safe interruption markers. |
| 2. Body and hands | Blend local rotations along the shortest quaternion arc. Normalize competing override weights per joint. Apply additive breathing, posture and emotion relative to a reference pose with bounded amplitude. Reserve left and right hands independently. |
| 3. Attention and expression | Eyes lead, head and torso follow within contact limits. Blend lids, brows, cheeks and mouth independently. Speech owns jaw opening and lip closure. Preserve compatible smiles and cheek movement. Use measured audio amplitude initially. Visemes require real timing data. |
| 4. Contacts and props | Solve feet, elbows, wrists and fingers against reachable targets. Recompute world transforms after changing parents. Keep the book on a stable anchor with two grip targets. While supporting the chin, follow a jaw-safe target and reduce head motion before violating reach. |
| 5. Secondary motion and draw | Apply ear, tail, hair and clothing follow-through within bounds. Evaluate joint and garment corrections, build the skinning palette and draw once. On resume reset stale simulation velocities and resample current speech. |

Interruption acts on the conflicting body parts. Sleep and safety constraints take precedence, followed by user locks, deliberate actions, reactive gestures and idle variation. A wink can coexist with a nod. A two-handed book hold blocks an eye rub until a hand is safely released. Never blend two unrelated grips halfway. During a weight transfer, plan the next legal route from the nearest safe support point. Drop expired requests. A missing asset releases its reservations and returns to a valid pose.

## The five behavior tests

| Situation | 3D result to inspect | Live2D interpretation and negative control |
| --- | --- | --- |
| Tired | Settle against a reachable backrest, or raise a free hand for a short eye rub. Coordinate eyelid closure, fingertips and hair. | Slow breath, softer eyes and slump. The current stool has no backrest. Skip the lean there. Skip the rub if glasses obstruct contact or both hands are busy. |
| Reading | Use an existing book, stable grip and page targets. Follow a line, return to its start on the next line, glance up on interruption and resume. | Lower gaze and settle. Without page layout use a general downcast reading gaze. Test missing book, missing layout and interrupted grip separately. |
| Excited | Lean forward with increasing energy and an open-hand gesture. Let speech, expression, ears and tail overlap. | Use available facial and body channels. Keep a planted foot or seated pelvis stable. With full hands, express enthusiasm through face and torso. |
| Thinking | Support chin, keep breathing and allow a small eye movement. Start speaking, then free the hand for a requested wave. | Thoughtful gaze and tilt. Test either hand, a blocked reach, lip sync during contact and cancellation halfway through reaching. |
| Comfortable | Occasionally shift weight or tuck the legs on a suitable seat, then settle into a different idle. Permit long stretches of stillness. | Subtle idle variation. No automatic seating on an absent chair, no random world mutation and no override of a pinned pose or reduced-motion preference. |

**Combination test** — Start reading cross-legged. Aiko hears the user and glances up. She becomes excited and answers while keeping the book stable. She is asked to wave. If the book cannot be supported one-handed, defer or decline the wave. After a controlled release, wave once and return to reading. Switch renderers during the sequence and confirm that the book state, conversation and audio survive.

## Renderer choice and failure handling

- Add a local **Settings → Avatar → Live2D / 3D** preference. Show the effective renderer, loading status, reduced-motion option and any fallback reason. Offer retry. Keep Live2D available. Changing the renderer must not change her identity, voice, world, relationship or model settings on another device.
- Send a versioned readiness report per authenticated connection after loading. Bind it to the server's connection identity, model revision and mount generation. Intersect reported IDs with trusted definitions. Expire reports on disconnect or replacement. Never accept arbitrary instructions from a client into prompts.
- For chat use the initiating visible display. For voice prefer the visible voice owner. Otherwise use the most recently active visible display from the [web hub](../../app/web/server.py). Secondary displays interpret the same event locally. A hidden 3D window cannot expand the menu on a visible 2D phone. With no visible display keep independent life running and avoid claims of visible performance.
- Negotiate protocol support. Old clients retain their original payloads. Deliver each event once per display, with a deduplication ID. Reconnect restores sustained state only. During switching, preload and verify the target, transfer one current snapshot, release the previous subscriptions, then hand over drawing. Refresh availability immediately. Ignore stale loads, late acknowledgements and requests from the old generation.
- Exercise load failure, authenticated paired access, WebGL context loss, unavailable GPU features and both renderers failing. Restore Live2D where possible and keep chat usable with a clear missing-model state otherwise. Dispose GPU resources, timers, event subscriptions and blob URLs. Bundle only authorized runtime assets. Keep purchased art and derived assets private.

## Delivery order and exit criteria

| Milestone | Work and evidence required before moving on |
| --- | --- |
| 1. Freeze the baseline | Capture the existing Live2D channel trace and private 3D clips. Define versioned action, state, event, result and asset fixtures. With one 2D and one 3D fake client, prove distinct menus, stale-action rejection and old-client compatibility. |
| 2. Build the mixer in isolation | Reproduce all six transitions, three idle families, facial controls and gaze with no imports from the Live2D parameter adapter. Verify joint continuity, planted contacts, pause, seeking and interruptions in the private viewer. |
| 3. Connect one complete action | Implement the first proof above through synthetic chat and Live proposals. Trace offered → chosen → admitted → played → released. Include a blocked hand, renderer switch, invalid name and no-action case. Check that the gesture never leaks into speech or transcript. |
| 4. Author the five behaviors | Add one tested behavior at a time. Start with excitement and comfortable seating, then fatigue, chin support refinements and reading. Replay the combination test. Inspect front, side and rear views in each wardrobe on evaluated meshes. Record contact errors and any clipping. |
| 5. Integrate as opt-in | Test the playground, desktop rail, floating mobile view and detached persona window. Preserve scaling, mood tint, voice ownership, global cursor, sleep, visibility and automatic outfits. Test a paired phone alongside desktop and repeat switching during speech. |
| 6. Decide readiness | Repeat the [coverage audit](../reviews/aiko-3d-readiness.md) for all installed expressions, motions, gestures, effects and settings. Compare semantic outcomes as well as recordings. Measure load time, frame time, peak GPU memory, hidden-window activity and repeated mount cleanup on target devices. Keep default selection unchanged until reviewed. |

For each milestone, use fictional sessions and isolated stores. Record model version, seed, event timing, selected action, resource conflicts, fallback and final state. Make tests fail on invalid transforms, repeated events, leaked reservations, stuck expressions or stale controls. Use the managed Python test runner, focused TypeScript tests, project lint and actual browser captures. A passing channel trace alone cannot verify contact quality.

**Adding a future animation** should require an authored clip or procedural behavior, a private binding, a reviewed semantic description and compatibility tests. A new rig feature may need a new solver or resource type. A new gesture using existing resources should require no changes to Live2D, the streaming parser or the shared prompt templates.
