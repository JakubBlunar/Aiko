import { expect, it } from "vitest";
import { neutral, type Context } from "./catalogue";
import { Director } from "./director";

const excited = { ...neutral, reaction: "excited", arousal: 0.94, valence: 0.8 };
const fixed = { ...neutral, gaze: [0, 0] as [number, number] };
const rig = () => new Director(neutral, () => 0.5);

function trace(ctx: Context, fps = 60) {
  const d = rig();
  d.sample(0, ctx);
  const frames = Array.from({ length: 5 * fps }, (_, i) => d.sample((i + 1) / fps, ctx));
  return frames.slice(fps);
}

function travel(values: number[]) {
  return values.slice(1).reduce((sum, value, i) => sum + Math.abs(values[i] - value), 0);
}

it("varies the pace with arousal and moves tension away from the tail base", () => {
  const motion = (ctx: Context) => {
    const f = trace(ctx);
    const sweep = (i: number) => travel(f.map((v) => v.tail[i][1]));
    return { base: sweep(0), tip: sweep(5), ear: f[60].ears[0].bend };
  };
  const quiet = motion({ ...fixed, arousal: 0.05 });
  const alert = motion({ ...fixed, arousal: 0.94 });
  const positive = motion(excited);
  const uneasy = motion({ ...excited, reaction: "frustrated", valence: -0.8 });
  expect(alert.base).toBeGreaterThan(quiet.base * 3);
  expect(positive.ear).toBeLessThan(-10);
  expect(uneasy.ear).toBeGreaterThan(7);
  expect(uneasy.tip).toBeGreaterThan(uneasy.base * 2);
  expect(uneasy.base).toBeLessThan(positive.base * 0.5);
  expect(motion({ ...fixed, mood: "sad" }).ear).toBeGreaterThan(10);
  expect(motion({ ...fixed, valence: 0.8 }).ear).toBeLessThan(
    motion({ ...fixed, valence: -0.8 }).ear,
  );
  for (const change of [
    { lowEnergy: true },
    { thinking: true },
    { activity: "reading" },
    { voice: "listening" },
  ])
    expect(motion({ ...excited, ...change }).base).toBeLessThan(positive.base * 0.8);
});

it("leads with the ear facing the gaze and lets its tip catch up", () => {
  const d = rig();
  d.sample(0, fixed);
  const look = { ...fixed, gaze: [1, 0] as [number, number] };
  for (let i = 1; i <= 12; i++) d.sample(i / 60, look);
  const [a, b] = d.sample(13 / 60, look).ears;
  expect(a.swivel).toBeGreaterThan(b.swivel);
  expect(a.bend).toBeGreaterThan(b.bend + 8);
  expect(Math.abs(a.tip - a.bend)).toBeGreaterThan(1);
  const tired = d.sample(2.2, { ...fixed, reaction: "tired" });
  expect(tired.ears[0].bend).toBeGreaterThan(10);
});

it("retains a continuous wave across frame rates and interrupted explicit gestures", () => {
  const a = trace(excited, 30),
    b = trace(excited, 60);
  for (const [i, frame] of a.entries())
    expect(frame.tail[3][1]).toBeCloseTo(b[2 * i + 1].tail[3][1], 5);
  const d = rig();
  d.sample(0, neutral);
  for (const [i, name] of ["tail_wag_fast", "tail_flick", "tail_wag_slow", "tail_wag"].entries()) {
    const t = 0.32 * (i + 1);
    const prev = d.sample(t, neutral);
    expect(d.cue({ name }, t)).toBe(true);
    const now = d.sample(t, neutral);
    expect(now.tail).toEqual(prev.tail);
    expect(now.active).toEqual([name]);
  }
  expect(d.sample(4, neutral).active).toEqual([]);
});

it("keeps authored ear expressions and fades explicit wiggles over the resting pose", () => {
  const d = rig();
  d.sample(0, fixed);
  d.cue({ name: "pout" }, 0);
  const pout = d.sample(1, fixed);
  expect(pout.ears[1].bend).toBeGreaterThan(12);
  d.cue({ name: "ear_wiggle", duration: 1 }, 1);
  const a = d.sample(1.2, fixed).ears[0].bend;
  const b = d.sample(1.32, fixed).ears[0].bend;
  expect(Math.abs(a - b)).toBeGreaterThan(10);
  expect(Math.abs(d.sample(4, fixed).ears[0].bend)).toBeLessThan(0.1);
});

it("reduces movement during sleep, honors stillness and clears overrides on suspension", () => {
  for (const override of [
    { reduced: true },
    { listenPosture: "hold_still" },
    { sleep: "asleep" },
  ]) {
    const d = rig();
    d.sample(0, excited);
    d.cue({ name: "tail_wag_fast", duration: 20 }, 0);
    d.cue({ name: "ear_wiggle", duration: 20 }, 0);
    let frame;
    for (let i = 1; i <= 6; i++) frame = d.sample(i, { ...excited, ...override });
    expect(Math.max(...frame!.tail.flat().map(Math.abs))).toBeLessThan(0.01);
    if (!override.sleep) expect(Math.abs(frame!.ears[0].bend)).toBeLessThan(0.01);
    d.suspend();
    expect(d.sample(12, neutral).active).toEqual([]);
  }
});
