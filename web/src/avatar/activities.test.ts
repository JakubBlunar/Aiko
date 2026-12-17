import { expect, it } from "vitest";
import { Director } from "./director";
import { neutral } from "./catalogue";
import { pageTarget } from "./activities";

it("reserves the mouth before speech, through meter gaps and after the output queue drains", () => {
  const d = new Director(neutral);
  const grin = { ...neutral, reaction: "amused" };
  expect(d.sample(0, grin).face.Grin).toBe(0);
  expect(d.sample(0.15, grin).face.Grin).toBe(0);
  expect(d.sample(0.6, grin).face.Grin).toBeGreaterThan(0.5);
  expect(d.sample(0.8, { ...grin, thinking: true }).face.Grin).toBe(0);
  for (const [i, amplitude] of [0, 0.5, 0, 0.3, 0].entries()) {
    const f = d.sample(1 + i * 0.25, { ...grin, speaking: true, amplitude });
    expect(f.face.Grin).toBe(0);
    expect(f.face.Speak).toBeCloseTo(amplitude * 1.35);
  }
  expect(d.sample(2.4, { ...grin, amplitude: 0.3 }).face.Grin).toBe(0);
  expect(d.sample(3, grin).face.Grin).toBe(0);
  const half = d.sample(3.21, grin).face.Grin;
  expect(half).toBeGreaterThan(0);
  expect(half).toBeLessThan(d.sample(3.5, grin).face.Grin);
});

it("rubs after sustained tiredness, then rests and protects the eyes from glasses", () => {
  const tired = { ...neutral, mood: "tired" };
  const d = new Director(tired, () => 0);
  expect(d.sample(0, tired).rub).toEqual([0, 0]);
  const lift = d.sample(2.9, tired);
  expect(lift.rub[1]).toBeGreaterThan(lift.rub[0]);
  const contact = d.sample(3.7, tired);
  expect(contact.rub).toEqual([1, 1]);
  expect(contact.blink).toEqual([1, 1]);
  expect(contact.available).not.toContain("wave");
  expect(d.cue({ name: "hold_book" }, 4)).toBe(false);
  expect(d.sample(6.5, tired).rub).toEqual([0, 0]);
  d.sample(7, tired);
  expect(d.sample(11, tired).rub).toEqual([0, 0]);
  for (const override of [
    { accessories: { eyeglasses: true } },
    { sleep: "asleep" },
    { reduced: true },
    { speaking: true },
    { activity: "reading" },
  ]) {
    expect(d.sample(12, { ...tired, ...override }).available).not.toContain("rub_eyes");
  }
});

it("lets low vitality trigger a quiet rub but never interrupts listening", () => {
  const d = new Director(neutral, () => 0);
  const low = { ...neutral, lowEnergy: true };
  d.sample(0, { ...low, voice: "listening" });
  expect(d.sample(4, low).rub).toEqual([0, 0]);
  expect(d.sample(7.7, low).rub).toEqual([1, 1]);
  d.sample(8, { ...low, speaking: true });
  expect(d.sample(8.7, low).rub).toEqual([0, 0]);
});

it("returns to the next line, crosses the gutter and looks up without losing the place", () => {
  expect(pageTarget(0.1)[0]).toBeGreaterThan(pageTarget(2.1)[0]);
  expect(pageTarget(2.45)[1]).toBeLessThan(pageTarget(0)[1]);
  expect(pageTarget(2.45 * 8)[0]).toBeLessThan(0);
  const ctx = { ...neutral, activity: "reading a paperback" };
  const d = new Director(ctx);
  d.sample(0, neutral);
  d.sample(0.5, ctx);
  const reading = d.sample(1.7, ctx);
  expect(reading.book).toBe(1);
  const talking = d.sample(2.8, { ...ctx, speaking: true });
  expect(talking.book).toBe(1);
  expect(talking.pageFocus).toBeLessThan(0.01);
  const back = d.sample(3.8, ctx);
  expect(back.pageFocus).toBeGreaterThan(0.99);
  expect(back.eyes[0]).toBeLessThan(reading.eyes[0]);
  expect(d.sample(4, neutral).book).toBeGreaterThan(0);
  expect(d.sample(5, neutral).book).toBe(0);
  expect(d.sample(6, neutral).available).toContain("wave");
});

it("releases both props on posture changes or suspension and honors reduced motion", () => {
  const d = new Director(neutral);
  d.sample(0, neutral);
  expect(d.cue({ name: "hold_book" }, 0)).toBe(true);
  expect(d.sample(2, neutral).book).toBe(1);
  d.cue({ name: "sit" }, 2);
  expect(d.sample(3, neutral).book).toBe(0);
  d.sample(5, neutral);
  d.cue({ name: "rub_eyes" }, 5);
  expect(d.sample(6.4, neutral).rub[0]).toBe(1);
  d.suspend();
  expect(d.sample(8, neutral).rub).toEqual([0, 0]);
  const reduced = { ...neutral, attention: "book", reduced: true };
  expect(d.sample(9, reduced).book).toBe(1);
  expect(d.sample(11, reduced).eyes[0]).toBeCloseTo(0);
});
