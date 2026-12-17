import { expect, it } from "vitest";
import { HairMotion } from "./hair";
import { Director } from "./director";
import { neutral } from "./catalogue";

it("trails a head turn, swings through and settles without cursor input", () => {
  const d = new Director(neutral, () => 0.5);
  d.sample(0, neutral);
  expect(d.cue({ name: "shake" }, 0)).toBe(true);
  const frames = Array.from({ length: 72 }, (_, i) => d.sample((i + 1) / 24, neutral).hair);
  const tip = frames.map((f) => f.tip[0]);
  expect(Math.max(...tip)).toBeGreaterThan(2);
  expect(Math.min(...tip)).toBeLessThan(-2);
  expect(Math.abs(tip.at(-1)!)).toBeLessThan(0.5);
  expect(frames.some((f) => Math.abs(f.locks[0].end[0] - f.locks[1].end[0]) > 3)).toBe(true);
  expect(frames.some((f) => Math.abs(f.pony[0] - f.tip[0]) > 1)).toBe(true);
});

it("tracks the same arc at phone and desktop rates and discards stale velocity", () => {
  const simulate = (fps: number) => {
    const hair = new HairMotion();
    hair.sample([0, 0, 0], 1, false);
    for (let i = 1; i < fps; i++)
      hair.sample([0, 0, 12 * Math.sin((i * Math.PI * 2) / fps)], 1 / fps, false);
    return hair.sample([0, 0, 0], 1 / fps, false).tip[0];
  };
  expect(Math.abs(simulate(30) - simulate(60))).toBeLessThan(0.1);
  const hair = new HairMotion();
  hair.sample([0, 0, 10], 0.1, false);
  expect(Math.hypot(...hair.sample([0, 0, -12], 1, false).tip)).toBe(0);
  expect(Math.hypot(...hair.sample([8, 2, 12], 0.1, true).pony)).toBe(0);
});
