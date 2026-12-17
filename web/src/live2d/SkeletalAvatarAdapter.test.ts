import { expect, it } from "vitest";
import { SkeletalAvatarAdapter } from "./SkeletalAvatarAdapter";
import { buildManifest, buildStoreSnapshot } from "./__fixtures__/test-manifest";
import { createAvatarChannels } from "./createAvatarChannels";
import { createEngineState } from "./state";
import { AvatarEngine } from "./AvatarEngine";
import { LipsyncChannel } from "./channels/LipsyncChannel";
import { OverlayChannel } from "./channels/OverlayChannel";

function fixture() {
  let now = 0;
  const manifest = buildManifest({
    lip_sync_ids: ["ParamMouthOpenY"],
    expression_params: {
      grin: [{ param_id: "Param54", on_value: 30 }],
      tear: [{ param_id: "Param59", on_value: 30 }],
    },
    motions: { Tap: [{ name: "nod", file: "nod.motion3.json" }] },
  });
  const rig = new SkeletalAvatarAdapter(manifest, {
    nod: { seconds: 1, loop: false, tracks: { ParamAngleY: [[0,0],[.5,-12],[1,0]] } },
  }, () => now);
  return { rig, manifest, advance: (delta: number) => { now += delta; } };
}

it("isolates frame writes, left wink, eyes, wardrobe and the crossed-arm mutex", () => {
  const {rig} = fixture();
  rig.setParam("Param61",30);
  rig.setParam("Param62",30);
  rig.setParam("ParamEyeLOpen",0);
  rig.expression("tear");
  const off = rig.onBeforeModelUpdate(() => rig.setParam("Param59",12));
  expect(rig.sampleFrame()).toMatchObject({
    folded: 1, blink: [1,0], face: { Tears: .4, "Violet L": 1, "Violet R": 0 },
  });
  off();
  expect(rig.sampleFrame().face.Tears).toBe(1);
  rig.resetExpression();
  rig.setParam("Param16",30);
  expect(rig.sampleFrame()).toMatchObject({ folded: 0, outfit: "pajamas_hooded", face: {Tears:0} });
  rig.setParam("Param17",30);
  expect(rig.sampleFrame().outfit).toBe("pajamas");
});

it("releases the blocking grin under real pre-model lipsync, then detaches", () => {
  const {rig,manifest} = fixture();
  rig.expression("grin");
  expect(rig.sampleFrame().face.Grin).toBe(1);
  const engine = new AvatarEngine({
    manifest, engineState:createEngineState(),
    getStoreSnapshot: () => buildStoreSnapshot({audioAmplitude: .8}),
    scheduleFrame: () => 1, cancelFrame: () => {},
  });
  engine.register(new LipsyncChannel());
  engine.start(rig);
  const face = rig.sampleFrame().face;
  expect(face.Speak).toBeGreaterThan(0);
  expect(face.Grin).toBe(0);
  engine.stop();
  expect(rig.sampleFrame().face.Speak).toBe(0);
});

it("layers a timed nod over lean and honors priority, expiration and gaze bounds", () => {
  const {rig, advance} = fixture();
  rig.focus(2,-3);
  rig.setParam("ParamAngleY",-2);
  rig.motion("Tap",0);
  advance(500);
  rig.motion("Tap",0,1);
  expect(rig.sampleFrame().head[0]).toBe(14);
  expect(rig.sampleFrame().gaze).toEqual([1,-1]);
  advance(500);
  expect(rig.sampleFrame().head[0]).toBe(2);
  expect(rig.sampleFrame().motion).toBeUndefined();
});

it("keeps explicit cues visible over ambient writes and restores the current baseline", () => {
  const { rig, manifest } = fixture();
  const channel = new OverlayChannel();
  const engine = new AvatarEngine({
    manifest: {
      ...manifest,
      overlays: { blush: { param_id: "Param58", on_value: 30, decay_ms: 500, label_en: "blush" } },
    },
    engineState: createEngineState(), getStoreSnapshot: () => buildStoreSnapshot(),
    scheduleFrame: () => 1, cancelFrame: () => {},
  });
  engine.register(channel);
  engine.start(rig);
  channel.onOverlay({ name: "blush", until: 500 });
  channel.tickTier3(100, .03);
  rig.setParam("Param58", 6);
  expect(rig.sampleFrame().face.Blush).toBe(1);
  channel.tickTier3(500, .03);
  expect(rig.sampleFrame().face.Blush).toBe(.2);
  channel.onOverlay({ name: "blush", until: 800 });
  channel.tickTier3(600, .03);
  engine.stop();
  expect(rig.sampleFrame().face.Blush).toBe(.2);
});

it("rebuilds the whole channel stack without carrying gestures or frame callbacks across rigs", () => {
  const pending = new Map<number, FrameRequestCallback>();
  let time = 10;
  let handle = 0;
  function mount() {
    const { rig, manifest } = fixture();
    manifest.capabilities = { ...manifest.capabilities, has_wink: true };
    const engine = new AvatarEngine({
      manifest, engineState: createEngineState(), now: () => time,
      getStoreSnapshot: () => buildStoreSnapshot({ audioAmplitude: .7 }),
      scheduleFrame: cb => { pending.set(++handle, cb); return handle; },
      cancelFrame: id => { pending.delete(id); },
    });
    engine.register(...createAvatarChannels());
    engine.start(rig);
    return { engine, rig };
  }
  function step() {
    time += 34;
    for (const [id, cb] of [...pending]) {
      pending.delete(id);
      cb(time);
    }
  }
  const a = mount();
  a.engine.dispatchOverlay({ name: "wink_right", expiresAt: Date.now() + 1500 });
  step();
  expect(a.rig.sampleFrame().blink).toEqual([0, 1]);
  expect(a.rig.sampleFrame().face.Speak).toBeGreaterThan(0);
  a.engine.pause();
  expect(pending.size).toBe(0);
  a.engine.resume();
  expect(pending.size).toBe(2);
  a.engine.stop();
  expect(pending.size).toBe(0);
  const b = mount();
  step();
  expect(b.rig.sampleFrame().blink).toEqual([0, 0]);
  expect(a.rig.sampleFrame().face.Speak).toBe(0);
  b.engine.stop();
  expect(pending.size).toBe(0);
});
