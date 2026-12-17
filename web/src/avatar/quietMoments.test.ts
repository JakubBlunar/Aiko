import { expect, it } from "vitest";
import { neutral } from "./catalogue";
import { Director } from "./director";

it("perks one ear before the sideways glance, then lets the cursor take over", () => {
  const d = new Director(neutral, () => 0);
  d.sample(0, neutral);
  const early = d.sample(5.14, neutral);
  expect(early.moment.ears[1]).toBeLessThan(-15);
  expect(early.moment.glance).toBeCloseTo(0);
  const look = d.sample(6.1, neutral);
  expect(look.moment.tilt).toBeLessThan(-6);
  expect(look.eyes[0]).toBeLessThan(-0.25);
  const mouse = { ...neutral, gaze: [1, 0] as [number, number] };
  d.sample(6.2, mouse);
  const active = d.sample(6.55, mouse);
  expect(active.moment.name).toBeUndefined();
  expect(active.eyes[0]).toBeGreaterThan(0.5);
  expect(d.sample(7, neutral).moment.name).toBeUndefined();
});

it("varies quiet movements and never queues a late idle behind an interruption", () => {
  const d = new Director(neutral, () => 0.5);
  d.sample(0, neutral);
  const rest = d.sample(9, neutral);
  expect(rest.blink).toEqual([1, 1]);
  expect(rest.moment.shoulder).toBeGreaterThan(2);
  expect(d.sample(30, neutral).moment.name).toBe("listen_sideways");
  expect(d.sample(51, neutral).moment.name).toBe("loosen_neck");
  d.suspend();
  expect(d.sample(52, neutral).moment.name).toBeUndefined();
  for (const change of [
    { reduced: true },
    { voice: "listening" },
    { speaking: true },
    { activity: "reading" },
    { attention: "user" },
    { sleep: "asleep" },
    { thinking: true },
    { reaction: "sad" },
    { amplitude: 0.3 },
  ]) {
    const busy = { ...neutral, ...change };
    const director = new Director(busy, () => 0.5);
    director.sample(0, busy);
    expect(director.sample(9, busy).moment.name).toBeUndefined();
    expect(director.sample(12, neutral).moment.name).toBeUndefined();
  }
});

it("stretches once per activity after a seat transition and keeps control of both hands", () => {
  const d = new Director(neutral, () => 0.5);
  const ctx = { ...neutral, activity: "stretching", posture: "sitting" };
  expect(d.sample(0, ctx).stretch).toEqual([0, 0]);
  expect(d.sample(3, ctx).arm).toBe("stretch");
  const lift = d.sample(3.75, ctx);
  expect(lift.stretch[0]).toBeGreaterThan(lift.stretch[1]);
  const top = d.sample(5, ctx);
  expect(top.stretch).toEqual([1, 1]);
  expect(top.blink).toEqual([1, 1]);
  for (const name of ["wave", "rest_chin", "hold_book", "rub_eyes", "stretch"])
    expect(d.cue({ name }, 5)).toBe(false);
  expect(d.sample(9, ctx).stretch).toEqual([0, 0]);
  expect(d.sample(23, ctx).arm).toBeUndefined();
  d.sample(24, { ...ctx, activity: "idle" });
  expect(d.sample(25, ctx).arm).toBe("stretch");
});

it("releases a world stretch smoothly for conversation and never replays it on resume", () => {
  const ctx = { ...neutral, activity: "stretching" };
  const d = new Director(ctx);
  d.sample(0, ctx);
  const before = d.sample(0.8, ctx);
  const talking = { ...ctx, speaking: true, amplitude: 0.35 };
  expect(d.sample(0.81, talking).stretch).toEqual(before.stretch);
  const half = d.sample(1.24, talking);
  expect(half.stretch[0]).toBeCloseTo(before.stretch[0] / 2);
  expect(half.face.Speak).toBeGreaterThan(0);
  expect(d.sample(2, talking).stretch).toEqual([0, 0]);
  d.suspend();
  expect(d.sample(9, ctx).arm).toBeUndefined();
  expect(d.sample(10, { ...ctx, reduced: true }).available).not.toContain("stretch");
  expect(d.sample(11, { ...ctx, activity: "reading" }).available).not.toContain("stretch");
});
