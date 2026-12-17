import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { expect, it } from "vitest";
import { neutral } from "./catalogue";
import { Director } from "./director";
import { Mixer, decode, position, skinTransform } from "./mixer";
import type { Bundle } from "./renderer";
import { standingHabits } from "./standingIdles";

const rig: Bundle = JSON.parse(
  gunzipSync(readFileSync("../app/core/persona/models/aiko/aiko.json.gz")).toString(),
);
const mixer = new Mixer(rig);
function point(p: Float32Array, name: string) {
  const { index, pivot } = rig.joints[name];
  return position(p.subarray(index * 8, index * 8 + 8), pivot);
}
const gap = (a: number[], b: number[]) => Math.hypot(...a.map((v, i) => v - b[i]));

it("varies the automatic standing moments without borrowing an occupied arm", () => {
  const d = new Director(neutral, () => 0.5);
  const seen = new Set<string>();
  let hips = 0;
  for (let i = 0; i < 1100; i++) {
    const f = d.sample(i / 4, neutral);
    if (f.handOnHip) hips++;
    if (f.moment.upright) {
      expect(f.handOnHip).toBe(0);
      seen.add(f.moment.name!);
    }
  }
  expect(hips).toBeGreaterThan(0);
  expect(seen).toEqual(new Set(standingHabits.map((h) => h.name)));
});

it("respects reduced motion, attention, the seat and suspension", () => {
  for (const change of [
    { reduced: true },
    { voice: "listening" },
    { speaking: true },
    { thinking: true },
    { attention: "book" },
    { pinned: "sit" as const },
    { gaze: [0.3, 0] as [number, number] },
    { accessories: { crossed_arms: true } },
  ]) {
    const ctx = { ...neutral, ...change };
    const d = new Director(ctx, () => 0.5);
    d.sample(0, ctx);
    expect(d.sample(4, ctx, "hold_wrist").moment.upright).toBeUndefined();
    expect(d.sample(6, neutral).moment.upright).toBeUndefined();
  }
  const d = new Director(neutral, () => 0.5);
  d.sample(0, neutral, "brush_hair");
  expect(d.sample(2.2, neutral).moment.upright?.strand).toBeGreaterThan(0);
  d.suspend();
  expect(d.sample(25, neutral).moment.upright).toBeUndefined();
});

it("keeps the fronts of both soles grounded while lifting the heels", () => {
  for (const outfit of ["day", "pajamas"] as const) {
    const ctx = { ...neutral, outfit },
      d = new Director(ctx, () => 0.5);
    d.sample(0, ctx, "tiptoe_peek");
    const poses = [0, 1.3, 1.92, 2.4, 4.2].map((t) => mixer.evaluate(d.sample(t, ctx)).palette);
    for (const side of [".L", ".R"]) {
      const shoe = (outfit === "day" ? "Sneaker / sole" : "Night / sole") + side;
      const base = decode(rig.meshes.find((m) => m.name === shoe)!.v);
      const heights = poses.map((p) => {
        let sole = Infinity,
          heel = Infinity;
        for (let i = 0; i < base.length; i += 17) {
          const [, y, z] = position(skinTransform(p, base, i), Array.from(base.slice(i, i + 3)));
          sole = Math.min(sole, z);
          if (y > 0.005) heel = Math.min(heel, z);
        }
        return { sole, heel };
      });
      for (const h of heights) expect(Math.abs(h.sole - heights[0].sole)).toBeLessThan(0.002);
      expect(heights[2].heel - heights[0].heel).toBeGreaterThan(0.03);
      expect(heights[4].heel).toBeCloseTo(heights[0].heel, 4);
    }
  }
});

it("reaches on either side and releases smoothly through a seat change or a wave", () => {
  for (const { name } of standingHabits)
    for (const side of [".L", ".R"])
      for (const cue of ["sit", "wave"]) {
        const d = new Director(neutral, () => (side === ".L" ? 0.6 : 0.3));
        d.sample(0, neutral);
        d.sample(1, neutral, name);
        const f = d.sample(3, neutral);
        expect(f.moment.name).toBe(name);
        const p = mixer.evaluate(f).palette;
        const wrist = point(p, "hand" + side);
        if (name === "brush_hair") expect(gap(wrist, point(p, "head"))).toBeLessThan(0.21);
        if (name === "rub_shoulder")
          expect(
            gap(
              point(p, "Middle3" + side),
              point(p, side === ".L" ? "upper_arm.R" : "upper_arm.L"),
            ),
          ).toBeLessThan(0.115);
        if (name === "hold_wrist")
          expect(gap(wrist, point(p, side === ".L" ? "hand.R" : "hand.L"))).toBeLessThan(0.1);
        expect(d.cue({ name: cue }, 3)).toBe(true);
        let last = point(p, "Middle3" + side);
        for (let i = 0; i <= 36; i++) {
          const frame = d.sample(3 + i / 24, neutral);
          const tip = point(mixer.evaluate(frame).palette, "Middle3" + side);
          expect(gap(last, tip), name + side + cue).toBeLessThan(0.1);
          last = tip;
          if (i === 36) expect(frame.moment.upright).toBeUndefined();
        }
      }
});
