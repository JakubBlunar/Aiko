# `web/src/live2d/` — Live2D engine + channel architecture

The Live2D component used to live entirely inside one ~1 300-line
React component (`Live2DAvatar.tsx`) with seven `useEffect` hooks
sharing refs, RAF loops, and overlapping pointer / store
subscriptions. That made it nearly impossible to reason about
*which* effect was writing *which* parameter on a given frame, and
unit-testing anything required spinning up jsdom + Pixi.

This module replaces that with an **event-driven channel
architecture**. The component shrinks to mount + Pixi setup +
dispose; everything that writes parameters lives in a
single-purpose channel registered on an `AvatarEngine`.

```
                 ┌───────────────────────────────────────────────┐
                 │              Live2DAvatar.tsx                 │
                 │   (Pixi setup + model load + engine boot)     │
                 └───────────────────────────────────────────────┘
                                       │
                  PixiLive2DAdapter ───┴─── WindowMouseSource
                                       │
                                ┌──────▼───────┐
                                │ AvatarEngine │
                                └──┬───┬───┬───┘
                                   │   │   │
            ┌──────────────────────┘   │   └──────────────────────┐
            │       fan-out events     │      RAF loops           │
            │                          │                          │
       Channels                  EngineState              StoreBridge
       (this dir)              (shared mutable          (Zustand → engine
                                 cross-channel)           dispatch events)
```

## Components

| File | Purpose |
|------|---------|
| `AvatarEngine.ts` | Owns the two RAF loops (tier-3 + gaze), the `beforeModelUpdate` hook, and fans store events out to every registered channel. Also manages `EngineState.exprSlotLockUntil` expiry. |
| `Live2DModelAdapter` (interface in `types.ts`) | Narrow surface every channel uses to drive the rig. `setParam`, `expression`, `motion`, `focus`, `onBeforeModelUpdate`. |
| `PixiLive2DAdapter.ts` | Production wrapper around `pixi-live2d-display`'s `Live2DModel`. Centralises the unsafe-cast plumbing in one place. |
| `WindowMouseSource.ts` | Production `MouseSource` — wires real `pointermove` / `focus` / `blur` events. |
| `StoreBridge.ts` | Subscribes to the Zustand store and turns each slice change into a discrete engine event (`dispatchReaction`, `dispatchOverlay`, …). Channels never touch the store directly. |
| `state.ts` | `EngineState` — shared mutable cross-channel coordination flags (e.g. `exprSlotLockUntil`, `tailWagBoostUntil`). |
| `math.ts` | `approach()` (critically-damped easing), `clamp()`. |
| `channels/` | Twelve `AvatarChannel` implementations. |
| `createAvatarChannels.ts` | Returns fresh channels in write order for each engine. |
| `SkeletalAvatarAdapter.ts` | Experimental mapping from the Alexia profile to joint, face and wardrobe values. Used in the private rig preview only. |
| `__fixtures__/` | `FakeAdapter`, `FakeClock`, `FakeMouseSource`, `ManualRaf`, `buildManifest` — the building blocks every channel test uses. |

## Channels

Each channel implements the `AvatarChannel` interface (see
`types.ts`). The engine fans events out only to channels that
implement the matching optional method, so adding a channel never
forces the engine to grow new event types.

| Channel | Hooks | What it does |
|---------|-------|--------------|
| `MotionChannel` | `onMotion`, `onTtsState` | LLM `[[motion:X]]` playback + auto-fire talk motions on TTS rising edge. |
| `OutfitChannel` | `tickTier3` | 3-way crossfade (`pajamas` / `pajamas_hooded` / `day`) with **additive** param-sum so shared params don't stomp each other during the transition. |
| `AccessoryChannel` | `tickTier3` | Persistent toggles, eye colour and outfit gates. |
| `OverlayChannel` | `onOverlay`, `tickTier3` | `[[overlay:X]]` param pulses + `expr:`-bound pulses. Writes `EngineState.exprSlotLockUntil` for cross-channel coordination. |
| `LipsyncChannel` | `tickPreModel` | Writes `ParamMouthOpenY` on **`beforeModelUpdate`** so the motion-manager can't clobber it (see §5 of `docs/alexia-model-notes.md`). |
| `ExpressionChannel` | `onReaction`, `onVoiceMode`, `onBackchannel`, `onExpressionSlotReleased` | Persistent reaction expression + voice-mode override + transient backchannel overlay. |
| `GestureChannel` | `onOverlay`, `tickTier3`, `tickPreModel` | Drives winks and ear wiggles. Plays `tail_wag_slow`, `tail_wag_fast`, and `tail_flick` on the tail joints after physics. The legacy `tail_wag` sets a boost deadline for `AmbientBodyChannel`. |
| `GazeChannel` | `tickGaze` | Mouse follow + conversation lock + **typed-listening (B8: eye-contact while `composing`)** + thinking drift + idle break + micro-saccades. |
| `AmbientBodyChannel` | `onReaction`, `tickTier3` | Auto-blush, auto-sweat, cat-tail sine, body-language sums (lean-in **(voice listening OR B8 typed `composing`)**, slump, excited bounce, breath, sass tilt). |
| `ReachChannel` | `onTouch`, `tickTier3`, `tickPreModel` | Adds a temporary lean after ambient body motion. |
| `IdleLifeChannel` | `tickPreModel` | Layers current activity, posture and embodiment on top of body angles and breath. |
| `SleepChannel` | `tickTier3`, `tickPreModel` | Runs last to soften movement and close the eyes during sleep. |

## Renderer lifecycle

The shared React mount starts the [native controller](../avatar/director.ts) when
the backend advertises Aiko's `rig_revision`. A saved Live2D choice, an unrelated
Cubism model or a failed 3D load with Alexia installed uses Pixi. Without Cubism
files the backend supplies a native profile and the app can retry a failed load.
The native renderer reads semantic store events and uses an independent skeleton, expression
mixer and WebGL2 canvas. It never feeds Cubism parameters to the rig. The [motion lab](../../../tools/rig-studio/animation-lab/README.md)
explains installation, testing and rollback.

The earlier, separate comparison study uses
`engine.register(...createAvatarChannels())` and `StoreBridge` with a
separate in-memory store. Each mount owns its engine, bridge, channels
and adapter. Stop the bridge and engine before disposing the canvas.
Create new instances on remount.

The skeletal adapter takes the profile and a table of linear motion
tracks indexed by motion name. Times are seconds. Call `sampleFrame()`
once before skinning. The adapter starts from sustained controls,
applies the selected expression, runs the engine's pre-model callbacks,
and samples motion offsets. Writes in those callbacks expire after
the frame so additive lean and breath cannot accumulate. An optional
`setOverlayParam` layer keeps a numeric pulse visible over ambient
updates. Expiry reveals that frame's sustained value. Pixi continues
to receive direct `setParam` writes. The renderer
owns geometry, transitions and display timing. The app lazily loads the native code.
The backend serves the compressed [runtime model](../../../app/core/persona/models/aiko/)
separately from the web build. The original Live2D atlas and Blender projects stay private.

### Native action discovery

On a successful first frame the client sends a version 1 `avatar_actions` message on
the existing socket. Updates replace the entire optional menu. The server binds the revision
to the connection and rejects older reports. A hidden or covered canvas retracts the list.
The hub prefers the visible typed turn, then the visible voice owner and then recent focus.
A Live2D or older client adds no native actions. The existing profile still supplies the common
gesture, motion and outfit vocabulary.

Only IDs defined in [avatar_actions.py](../../../app/core/persona/avatar_actions.py)
can enter the optional chat menu or Live schema. Chat uses the existing stripped
`[[motion:...]]` grammar. The menu is a volatile capability list at T6 and offers no topic.
Live can add a movement to an admitted `react_affectively` proposal. Both paths recheck
availability before dispatch. The existing motion envelope uses group `native` for these
requests. The 2D channel ignores unknown groups and the 3D director checks its own state.
No browser-supplied descriptions enter the prompt.

The native `rub_eyes`, `hold_book` and `stretch` gestures reserve both arms.
Quiet tiredness, reading and stretching in the world can also drive them
without a model command. A separate [idle layer](../avatar/quietMoments.ts)
handles short ear-led glances, slow blinks and neck rolls. The 3D
[interaction controller](../avatar/interactions.ts) reacts to listening,
tea activities and amusement. It releases the cup or the laughter gesture
when speech or listening takes priority. See the
[motion lab](../../../tools/rig-studio/animation-lab/README.md#speech-and-hand-gestures)
for speech buffering, hand targets and the paused page scan.

To add a gesture, define the semantic name and conditions in [catalogue](../avatar/catalogue.ts)
and [director](../avatar/director.ts), add the skeletal binding in [mixer](../avatar/mixer.ts),
then approve the description in the Python catalogue. Test the offered, interrupted and
unsupported cases. The mixer combines parent-relative rotations, then applies balance,
spine, chest, head, ear, tail, arm and jaw layers. The eyes lead the selected gaze target.
A sustained look shifts weight toward the opposite hip while standing. Two-link leg
solves preserve foot and toe placement. The weight shift fades over ten frames at
the standing end of each transition and stays off when seated or using reduced motion.
Standing wrists follow targets relative to the hips, with room for loose sleeves.
In quiet standing the director occasionally shifts weight and rests a hand on the
hip. The signed `handOnHip` weight runs from -1 (right) through 0 (rest) to 1 (left).
The renderer smooths the inside of that elbow bend. Gestures and seat transitions
take priority, and reduced motion disables spontaneous hand lifts.
Pose time is in seconds. Reversals land at a supported seat first.
Rendering and animation data decoding live in [renderer](../avatar/renderer.ts).

## Tick rates and write-discipline

The engine runs three independent loops; channels opt in to the
ones they care about:

- **`tickTier3`** — 60 Hz RAF for non-mouth parameter writes
  (envelopes, gestures, body language, outfit crossfade).
- **`tickGaze`** — 60 Hz RAF for `adapter.focus(x, y)`. Runs in
  its own loop so the gaze can sample mouse state at native
  refresh even if tier-3 work spikes.
- **`tickPreModel`** — fires inside the rig's
  `beforeModelUpdate` event. This includes lipsync, expression amplitude,
  gesture overrides, body adjustments and sleep. See
  `docs/alexia-model-notes.md` §5 for the motion-manager
  write-order trap that makes this hook mandatory for `ParamMouthOpenY`.

Discrete store changes (`onReaction`, `onMotion`, `onOverlay`, …)
fire immediately when the bridge sees a slice change — channels
don't need to poll snapshots for events. The
`getStoreSnapshot()` getter on `ChannelDeps` is for *per-tick*
state the channels do want to poll (mood, voiceMode, audioAmplitude).
The engine caches **one snapshot per tick invocation** so five
channels polling independently still allocate once; attach and
dispatch are live pulls. The three loops (tier-3, gaze, pre-model)
do **not** share a snapshot with each other — they are separate
RAF / ticker paths and the store can change between them
(e.g. `audioAmplitude`).

### The frame ceiling

"60 Hz" above is really "every animation frame", which on a 120 Hz
phone is 120 Hz. `EngineDependencies.maxFPS` (and `setMaxFPS` at
runtime) puts a floor on the gap between ticks for both RAF loops:
frames are still requested, so the loops stay vsync-aligned, but a
tick arriving inside the budget returns without doing channel work
and without consuming its elapsed time — `dt` still spans everything
since the last real tick, so nothing animates in slow motion.

Phones pass 30 fps, desktop passes 0 (uncapped). The value comes from
[`renderBudget.ts`](./renderBudget.ts), which also caps the Pixi
ticker and the canvas pixel ratio. **A channel must never assume a
tick rate** — always integrate against `dt`.

## Cross-channel coordination

A small set of flags live on `EngineState` so channels can
coordinate without coupling:

- `exprSlotLockUntil` — `OverlayChannel` writes this when an
  `expr:`-bound pulse fires; `ExpressionChannel` reads it to defer
  reaction writes; the engine fans `onExpressionSlotReleased` when
  the deadline passes.
- `tailWagBoostUntil` — `GestureChannel` writes this on
  `[[overlay:tail_wag]]`; `AmbientBodyChannel` reads it to scale
  the cat-tail sine's freq + amp for the boost window.
- `lastReaction` — engine-internal dedup so
  `dispatchReaction("neutral")` followed by another
  `"neutral"` doesn't re-fan.

## Testing

Vitest runs in **Node** with no jsdom — channels are pure TS, the
adapter is an interface, and the test fixtures (`FakeAdapter`,
`FakeClock`, `FakeMouseSource`, `ManualRaf`) replace every
otherwise-fragile dependency.

```bash
cd web && npm test
```

Channel tests live next to their implementations. The skeletal adapter
tests cover frame ownership, motion timing, channel ordering and teardown.
Check actual rendering separately in the matching viewer.

## How to add a channel

1. Create `channels/MyChannel.ts` implementing `AvatarChannel`.
2. Pick the lifecycle hooks you need (`attach`, `detach`,
   `onReaction`, `tickTier3`, …). Don't implement hooks you don't
   use — the engine skips them.
3. If you need cross-channel coordination, add a field to
   `EngineState` (and document **who writes** vs. **who reads**).
4. If you need a new store slice, add it to
   `ChannelStoreSnapshot` and dispatch from `StoreBridge`.
5. Write `MyChannel.test.ts` next to it. Use `FakeAdapter` + the
   relevant fixtures; don't reach for jsdom.
6. Register the channel in `createAvatarChannels.ts` in write order.
