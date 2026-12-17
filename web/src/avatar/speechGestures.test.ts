import { describe, expect, it } from "vitest";
import { neutral } from "./catalogue";
import { Director } from "./director";
import { SpeechGestures } from "./speechGestures";

const talk = { ...neutral, speaking: true, amplitude: 0.55 };

describe("conversational hands", () => {
  it.each([
    ["What do you think?", "warm", "offer"],
    ["Either tea or coffee?", "curious", "weigh"],
    ["Thank you!", "enthusiastic", "heart"],
    ["Take your time.", "neutral", "soothe"],
    ["", "concerned", "soothe"],
    ["", "excited", "open"],
    ["", "neutral", "beat"],
  ])("interprets %s with tone %s", (speechText, reaction, kind) => {
    const d = new Director(neutral);
    const ctx = { ...talk, speechText, reaction };
    d.sample(0, ctx);
    const frame = d.sample(0.78, ctx);
    expect(frame.gesture?.kind).toBe(kind);
    expect(Math.max(...frame.gesture!.lift)).toBeGreaterThan(0.9);
    expect(frame).not.toHaveProperty("speechText");
  });

  it("uses the meter for accents, skips silent chunks and softens low-energy delivery", () => {
    const sample = (amplitude: number, reaction: string, drive = 1) => {
      const g = new SpeechGestures();
      const ctx = { ...talk, amplitude };
      g.sample(0, 0, ctx, reaction, drive, true);
      return g.sample(0.7, 0.7, ctx, reaction, drive, true);
    };
    expect(sample(0, "excited")).toBeUndefined();
    expect(sample(0.7, "silence")).toBeUndefined();
    expect(sample(0.7, "earcon")).toBeUndefined();
    expect(sample(0.7, "neutral", 0)).toBeUndefined();
    expect(sample(0.7, "neutral")!.accent).toBeGreaterThan(sample(0.13, "neutral")!.accent);
    expect(sample(0.7, "tired")!.strength).toBeLessThan(sample(0.7, "neutral")!.strength);
  });

  it("transfers emphasis between hands for alternatives", () => {
    const d = new Director(neutral);
    const ctx = { ...talk, speechText: "There are two options." };
    d.sample(0, ctx);
    const first = d.sample(0.74, ctx).gesture!;
    const second = d.sample(1.81, ctx).gesture!;
    expect(first.lift[1]).toBeGreaterThan(0.98);
    expect(first.lift[0]).toBeLessThan(0.1);
    expect(second.lift[0]).toBeGreaterThan(0.98);
    expect(second.lift[1]).toBeLessThan(0.1);
  });

  it("finishes a stroke before taking a new clause and rests between beats", () => {
    const d = new Director(neutral, () => 0.1);
    const question = { ...talk, speechText: "Coming?" };
    const thanks = { ...talk, speechText: "Thank you!" };
    const first = d.sample(0, question).gesture!;
    expect(d.sample(0.9, thanks).gesture?.kind).toBe("offer");
    expect(d.sample(2.1, thanks).gesture).toBeUndefined();
    expect(d.sample(2.21, thanks).gesture).toBeUndefined();
    const next = d.sample(2.6, thanks).gesture!;
    expect(next.kind).toBe("heart");
    expect(next.side).toBe(first.side);
    expect(d.sample(4.8, thanks).gesture).toBeUndefined();
    expect(d.sample(6.2, { ...thanks, amplitude: 0.04 }).gesture).toBeUndefined();
    expect(d.sample(6.3, thanks).gesture?.kind).toBe("beat");
  });

  it("rests through sustained volume and ordinary chunk changes until a new stress", () => {
    const d = new Director(neutral, () => 0.5);
    const first = d.sample(0, talk).gesture!;
    for (let i = 1; i <= 600; i++) {
      const f = d.sample(i / 60, { ...talk, speechText: "Chunk " + Math.floor(i / 80) });
      if (i >= 120) expect(f.gesture).toBeUndefined();
    }
    d.sample(10.1, { ...talk, amplitude: 0.08 });
    const beat = d.sample(10.2, talk).gesture!;
    expect(beat.side).toBe(first.side);
    const lift = Math.max(...d.sample(11, talk).gesture!.lift);
    expect(lift).toBeGreaterThan(0.55);
    expect(lift).toBeLessThan(0.8);
  });

  it("keeps a lead through short pauses and can choose another after resting", () => {
    let roll = 0.9;
    const d = new Director(neutral, () => roll);
    const lead = d.sample(0, talk).gesture!.side;
    d.sample(2.2, talk);
    d.sample(6, talk);
    d.sample(6.1, neutral);
    const next = d.sample(6.3, talk).gesture!;
    expect(next.kind).toBe("unfold");
    expect(next.side).toBe(lead);
    d.sample(8.5, talk);
    d.sample(10, neutral);
    roll = 0.1;
    expect(d.sample(10.1, talk).gesture!.side).toBe(-lead);
  });

  it("leaves occupied hands alone and yields smoothly to explicit actions", () => {
    for (const override of [
      { reduced: true },
      { sleep: "asleep" },
      { voice: "listening" },
      { accessories: { crossed_arms: true } },
      { activity: "reading", posture: "sitting" },
    ]) {
      const d = new Director(neutral);
      expect(d.sample(0, { ...talk, ...override }).gesture).toBeUndefined();
    }
    for (const name of ["wave", "hold_book", "sit_crossed", "stretch"]) {
      const d = new Director(neutral);
      d.sample(0, talk);
      const before = d.sample(0.85, talk);
      expect(d.cue({ name }, 0.85)).toBe(true);
      expect(d.sample(0.85, talk).gesture?.lift).toEqual(before.gesture!.lift);
      expect(d.sample(1.42, talk).gesture).toBeUndefined();
      expect(d.sample(2.18, talk).gesture).toBeUndefined();
    }
  });

  it("drops gestures on suspend and respects reduced motion during speech", () => {
    const d = new Director(neutral);
    d.sample(0, talk);
    expect(d.sample(0.74, talk).gesture).toBeDefined();
    d.suspend();
    expect(d.sample(0.75, neutral).gesture).toBeUndefined();
    d.sample(1, talk);
    expect(d.sample(1.78, { ...talk, reduced: true }).gesture).toBeUndefined();
  });
});
