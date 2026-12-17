import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { expect, it } from "vitest";
import { neutral, type Context } from "./catalogue";
import { Director } from "./director";
import { Mixer, position, type Rig } from "./mixer";
import { seatedHabits, seatedPose } from "./seatedIdles";

const rig: Rig = JSON.parse(
  gunzipSync(readFileSync("../app/core/persona/models/aiko/aiko.json.gz")).toString(),
);
const mixer = new Mixer(rig);
const seats = ["sit", "sit_crossed"] as const;
const distance = (a: number[], b: number[]) => Math.hypot(...a.map((v, i) => v - b[i]));
const point = (p: Float32Array, name: string, local = rig.joints[name].pivot) => {
  const offset = rig.joints[name].index * 8;
  return position(p.subarray(offset, offset + 8), local);
};

it("mixes seated habits with the ordinary quiet moments without back-to-back repeats", () => {
  for (const pinned of seats) {
    const ctx = { ...neutral, pinned };
    const d = new Director(ctx, () => 0.5);
    const order: string[] = [];
    let previous;
    for (let i = 0; i < 800; i++) {
      const { moment, route } = d.sample(i / 4, ctx);
      if (route) expect(moment.name).toBeUndefined();
      if (moment.name && !previous) order.push(moment.name);
      previous = moment.name;
    }
    expect(new Set(order)).toEqual(
      new Set(["slow_blink", "loosen_neck", "listen_sideways", ...seatedHabits.map((h) => h.name)]),
    );
    expect(order.every((name, i) => name !== order[i - 1])).toBe(true);
  }
});

it("never queues a preview while busy or continues a stale idle after suspension", () => {
  const seated: Context = { ...neutral, pinned: "sit_crossed" };
  for (const change of [
    { reduced: true },
    { voice: "listening" },
    { speaking: true },
    { attention: "book" },
    { listenPosture: "hold_still" },
    { thinking: true },
    { pinned: "stand" as const },
    { gaze: [1, 0] as [number, number] },
  ]) {
    const ctx = { ...seated, ...change };
    const d = new Director(ctx, () => 0.5);
    d.sample(0, ctx);
    expect(d.sample(7, ctx, "cheek_rest").moment.name).toBeUndefined();
    expect(d.sample(9, seated).moment.name).toBeUndefined();
  }
  const d = new Director(seated, () => 0.5);
  d.sample(0, seated);
  d.sample(7, seated, "check_nails");
  expect(d.sample(9, seated).moment.lap?.inspect).toBe(1);
  const talk = { ...seated, speaking: true, amplitude: 0.6 };
  expect(d.sample(9.01, talk).moment.lap?.inspect).toBe(1);
  const releasing = d.sample(9.44, talk);
  expect(releasing.moment.lap?.inspect).toBeCloseTo(0.5);
  expect(releasing.face.Speak).toBeGreaterThan(0);
  expect(d.sample(10, seated).moment.name).toBeUndefined();
  d.sample(11, seated, "cheek_rest");
  d.suspend();
  expect(d.sample(12, seated).moment.name).toBeUndefined();
});

it("lets individual fingers take turns and pauses between phrases", () => {
  const taps = (t: number) => seatedPose("lap_rhythm", t, 1, 1).taps!;
  expect(taps(0.67)[3]).toBe(1);
  expect(taps(0.67)[0]).toBe(0);
  expect(taps(1.02)[0]).toBe(1);
  expect(taps(2.2)).toEqual([0, 0, 0, 0]);
  expect(taps(3.24)[0]).toBeGreaterThan(0.7);
});

it("keeps the free hand planted, meets the jaw on both sides and moves the feet for each seat", () => {
  for (const pinned of seats)
    for (const side of [1, -1])
      for (const { name } of seatedHabits) {
        const ctx = { ...neutral, pinned };
        const d = new Director(ctx, () => (side === 1 ? 0.6 : 0.3));
        const suffix = side === 1 ? ".L" : ".R",
          other = side === 1 ? ".R" : ".L";
        d.sample(0, ctx);
        const rest = mixer.evaluate(d.sample(7, ctx, name)).palette;
        const frame = d.sample(name === "lap_rhythm" ? 7.82 : 9.6, ctx);
        expect(frame.moment.name).toBe(name);
        const { palette: p } = mixer.evaluate(frame);
        const next = mixer.evaluate(d.sample(name === "lap_rhythm" ? 8.1 : 10.1, ctx)).palette;
        const hand = "hand" + suffix,
          foot = "foot" + suffix;
        expect(distance(point(p, "hand" + other), point(next, "hand" + other))).toBeLessThan(0.002);
        if (name === "cheek_rest") {
          expect(
            distance(point(p, hand), point(p, "head", [side * 0.075, -0.112, 1.539])),
          ).toBeLessThan(0.001);
        } else if (name === "check_nails") {
          expect(frame.eyes[1]).toBeLessThan(-0.2);
          expect(point(p, hand)[2]).toBeGreaterThan(1.36);
        } else {
          const swing = distance(point(p, foot), point(rest, foot));
          if (pinned === "sit") expect(swing).toBeGreaterThan(name === "settle_in" ? 0.1 : 0.018);
          else {
            expect(swing).toBeLessThan(0.002);
            expect(
              distance(point(p, "toes" + suffix), point(rest, "toes" + suffix)),
            ).toBeGreaterThan(0.005);
          }
        }
      }
});

it("releases the raised wrist into a wave without diving to the standing pose", () => {
  for (const pinned of seats) {
    const ctx = { ...neutral, pinned };
    const d = new Director(ctx, () => 0.25);
    d.sample(0, ctx);
    d.sample(7, ctx, "cheek_rest");
    let last = point(mixer.evaluate(d.sample(10, ctx)).palette, "Middle3.R");
    expect(d.cue({ name: "wave" }, 10)).toBe(true);
    for (let i = 0; i <= 40; i++) {
      const f = d.sample(10 + i / 24, ctx);
      const p = mixer.evaluate(f).palette;
      const tip = point(p, "Middle3.R");
      expect(distance(tip, last)).toBeLessThan(0.08);
      last = tip;
    }
    expect(last[2]).toBeGreaterThan(1.5);
  }
});
