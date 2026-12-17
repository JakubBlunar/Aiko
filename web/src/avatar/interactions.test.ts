import { expect, it } from "vitest";
import { Director } from "./director";
import { neutral } from "./catalogue";

const tea = { ...neutral, activity: "making_tea" };
const amused = { ...neutral, reaction: "amused" };

it("waits for a free pose, cradles a cup and tips it once per tea activity", () => {
  const d = new Director(neutral);
  d.sample(0, neutral);
  d.cue({ name: "sit" }, 0);
  expect(d.sample(1, tea).arm).toBeUndefined();
  expect(d.sample(3, tea).arm).toBe("sip_tea");
  const holding = d.sample(4.6, tea);
  expect(holding.interaction).toMatchObject({ cup: 1, sip: 0, tip: 0 });
  expect(holding.eyes[1]).toBeLessThan(0);
  for (const name of [
    "wave",
    "rub_eyes",
    "rest_chin",
    "stretch",
    "giggle",
    "hold_book",
    "sip_tea",
  ]) {
    expect(holding.available).not.toContain(name);
    expect(d.cue({ name }, 4.6)).toBe(false);
  }
  const sip = d.sample(7, tea);
  expect(sip.interaction).toMatchObject({ cup: 1, sip: 1, tip: 1 });
  expect(sip.blink).toEqual([1, 1]);
  expect(d.sample(9, tea).interaction).toMatchObject({ cup: 1, sip: 0, tip: 0 });
  expect(d.sample(11, tea).arm).toBeUndefined();
  expect(d.sample(25, tea).arm).toBeUndefined();
  d.sample(26, neutral);
  expect(d.sample(27, tea).arm).toBe("sip_tea");
});

it("lowers the cup for speech and ends a grip before taking a book", () => {
  const d = new Director(tea);
  d.sample(0, tea);
  d.sample(4, tea);
  const speaking = { ...tea, speaking: true, amplitude: 0.35 };
  expect(d.sample(4.1, speaking).face.Speak).toBeGreaterThan(0);
  const f = d.sample(4.4, speaking);
  expect(f.interaction.sip).toBeLessThan(0.4);
  expect(f.interaction.cup).toBe(1);
  const reading = { ...neutral, activity: "reading" };
  expect(d.sample(4.9, reading).book).toBe(0);
  const g = d.sample(6.1, reading);
  expect(g.book).toBe(1);
  expect(g.interaction.cup).toBe(0);
});

it("waits for a sustained amused reaction and does not replay a laugh after speech", () => {
  const d = new Director(neutral);
  d.sample(0, amused);
  expect(d.sample(0.5, amused).arm).toBeUndefined();
  expect(d.sample(0.7, amused).arm).toBe("giggle");
  const f = d.sample(1.51, amused);
  expect(f.interaction.laugh).toBeGreaterThan(0.9);
  expect(f.face.Blush).toBeGreaterThan(0.5);
  expect(f.face.Speak).toBe(0);
  expect(d.sample(4, amused).arm).toBeUndefined();
  d.sample(5, neutral);
  d.sample(6, amused);
  expect(d.sample(6.7, amused).arm).toBeUndefined();
  d.sample(20, neutral);
  d.sample(21, amused);
  expect(d.sample(22, { ...amused, amplitude: 0.3 }).arm).toBeUndefined();
  expect(d.sample(23, amused).arm).toBeUndefined();
});

it("offers the gestures only to a free rig and clears them when covered", () => {
  for (const name of ["giggle", "sip_tea"]) {
    const d = new Director(neutral);
    for (const override of [
      { reduced: true },
      { composing: true },
      { voice: "listening" },
      { thinking: true },
      { amplitude: 0.5 },
      { sleep: "asleep" },
      { accessories: { lollipop: true } },
      { activity: "reading" },
    ]) {
      const blocked = new Director({ ...neutral, ...override });
      expect(blocked.available()).not.toContain(name);
      expect(blocked.cue({ name }, 0)).toBe(false);
    }
    expect(d.cue({ name }, 0)).toBe(true);
    expect(d.sample(1, neutral).arm).toBe(name);
    d.suspend();
    expect(d.sample(1.25, neutral).arm).toBeUndefined();
  }
});

it("pricks the ears in sequence on listening onset, with a cooldown and stillness override", () => {
  const listen = { ...neutral, voice: "listening" };
  const d = new Director(neutral);
  d.sample(0, listen);
  const [a, b] = d.sample(0.11, listen).interaction.perk;
  expect(a).toBeGreaterThan(b);
  expect(d.sample(1.1, listen).interaction.perk).toEqual([0, 0]);
  d.sample(1.3, neutral);
  d.sample(1.4, listen);
  expect(d.sample(1.7, listen).interaction.perk).toEqual([0, 0]);
  for (const override of [
    { reduced: true },
    { listenPosture: "hold_still" },
    { listenPosture: "give_space" },
  ]) {
    d.sample(6, neutral);
    const ctx = { ...listen, ...override };
    d.sample(7, ctx);
    expect(d.sample(7.25, ctx).interaction.perk).toEqual([0, 0]);
  }
});
