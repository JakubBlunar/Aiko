import { expect, it } from "vitest";
import { facialCues, neutral } from "./catalogue";
import { Director } from "./director";
import { Expressions, handCues } from "./expressions";

function rig() {
  const d = new Director(neutral, () => 0.5);
  d.sample(0, neutral);
  return d;
}

it.each(facialCues)(
  "offers %s once, keeps speech and hand control, then restores the reaction",
  (name) => {
    const d = rig();
    const speaking = { ...neutral, reaction: "smug", speaking: true, amplitude: 0.41 };
    expect(d.sample(0.1, speaking).available).toContain(name);
    expect(d.cue({ name: "wave" }, 0.1)).toBe(true);
    expect(d.cue({ name }, 0.1)).toBe(true);
    const mid = d.sample(1, speaking);
    expect(mid.expression).toBe(name);
    expect(mid.facial?.weight).toBe(1);
    expect(mid.face.Speak).toBeCloseTo(0.41 * 1.35);
    expect(mid.face.Grin).toBe(0);
    expect(mid.arm).toBe("wave");
    expect(d.sample(1.3, { ...speaking, amplitude: 0 }).face.Speak).toBe(0);
    const end = d.sample(4, speaking);
    expect(end.facial).toBeUndefined();
    expect(end.expression).toBe("grin");
    expect(end.face.Purse).toBeUndefined();
  },
);

it("blends even repeated interruptions from the current pose without accumulating offsets", () => {
  const clips = new Expressions();
  clips.start("beam", 0);
  expect(clips.sample(0.9)?.Arc).toBe(1);
  for (const [i, name] of facialCues.entries()) {
    const t = 0.9 + i * 0.12;
    const before = clips.sample(t);
    clips.start(name, t);
    expect(clips.sample(t)).toEqual({ ...before, name });
  }
  expect(clips.sample(0.9 + facialCues.length * 0.12 + 4)).toBeUndefined();
});

it("lets the eyes come back first and keeps asymmetric poses separate from a wink", () => {
  const d = rig();
  d.cue({ name: "bashful" }, 0);
  expect(d.sample(0.9, neutral).eyes[1]).toBeLessThan(-0.5);
  const peek = d.sample(2.1, neutral);
  expect(peek.eyes[1]).toBeGreaterThan(0.1);
  expect(peek.face.Blush).toBe(1);
  d.cue({ name: "skeptical" }, 2.2);
  d.cue({ name: "wink_left" }, 2.2);
  const f = d.sample(2.95, neutral);
  expect(f.blink).toEqual([1, 0]);
  expect(f.facial!.lift[0]).toBeGreaterThan(f.facial!.lift[1]);
  expect(f.facial!.lid[0]).toBeLessThan(f.facial!.lid[1]);
});

it("keeps reduced motion still and clears the pose on sleep or renderer handoff", () => {
  const d = rig(),
    ctx = { ...neutral, reduced: true };
  d.cue({ name: "bashful" }, 0);
  const f = d.sample(0.9, ctx),
    base = rig().sample(0.9, ctx);
  expect(f.face.Blush).toBe(1);
  expect(f.head).toEqual(base.head);
  expect(f.eyes).toEqual(base.eyes);
  expect(f.earAccent).toEqual([0, 0]);
  expect(d.sample(1, { ...ctx, sleep: "asleep" }).facial).toBeUndefined();
  expect(d.cue({ name: "beam" }, 1)).toBe(false);
  expect(d.sample(1.2, neutral).facial).toBeUndefined();
  d.cue({ name: "beam" }, 1.3);
  d.suspend();
  expect(d.sample(2, neutral).facial).toBeUndefined();
});

it("times the crooked wink independently and lets a deadpan glance turn into a smile", () => {
  const d = rig();
  d.cue({ name: "playful_wink" }, 0);
  expect(d.sample(0.89, neutral).blink).toEqual([1, 0]);
  expect(d.sample(1.6, neutral).blink).toEqual([0, 0]);
  d.cue({ name: "side_eye" }, 2);
  const aside = d.sample(2.93, neutral);
  expect(aside.eyes[0]).toBeLessThan(-0.88);
  expect(aside.face.Smirk).toBe(0);
  const smile = d.sample(4.1, neutral);
  expect(Math.abs(smile.eyes[0])).toBeLessThan(0.2);
  expect(smile.face.Smirk).toBeGreaterThan(1);
});

it.each(Object.values(handCues).map(({ cue }) => cue))(
  "gives %s priority over speech beats while respecting occupied hands",
  (name) => {
    const ctx = { ...neutral, speaking: true, amplitude: 0.39, speechText: "What do you think?" };
    const d = rig();
    d.cue({ name }, 0);
    expect(d.sample(0.1, ctx).gesture).toBeUndefined();
    const active = d.sample(1, ctx);
    expect(active.handAccent).toBeGreaterThan(0.95);
    expect(active.gesture).toBeUndefined();
    expect(active.face.Speak).toBeCloseTo(0.39 * 1.35);
    expect(d.sample(4, ctx).gesture?.kind).toBe("offer");
    const waving = rig();
    waving.cue({ name: "wave" }, 0);
    waving.cue({ name }, 0.01);
    const f = waving.sample(1, neutral);
    expect(f.handAccent).toBeLessThan(0.01);
    expect(f.expression).toBe(name);
    const reduced = rig();
    reduced.cue({ name }, 0);
    const still = reduced.sample(1, { ...neutral, reduced: true });
    expect(still.handAccent).toBe(0);
    expect(still.facial?.weight).toBe(1);
  },
);

it("times the glance before the promise, the bow after contact and the wink with the V", () => {
  const clips = new Expressions();
  clips.start("pinky_promise", 0);
  expect(clips.sample(0.7)!.y).toBeLessThan(-0.6);
  expect(clips.sample(1.42)).toMatchObject({ promise: 1, beat: 1 });
  expect(clips.sample(1.42)!.y).toBeCloseTo(0);
  clips.start("grateful", 4);
  expect(clips.sample(4.85)!.heart).toBe(1);
  expect(clips.sample(5.4)).toMatchObject({ close: 1, lean: 8, pitch: 12, heart: 1 });
  clips.start("peace_sign", 8);
  expect(clips.sample(9)).toMatchObject({ peace: 1, wink: 1 });
  clips.start("gentle_no", 12);
  expect(clips.sample(12.56)!.turn).toBeGreaterThan(10);
  expect(clips.sample(13)!.turn).toBeLessThan(-8);
});

it("avoids a second jaw owner or hand contact during a face cue", () => {
  const d = rig();
  d.cue({ name: "awestruck" }, 0);
  const f = d.sample(0.8, neutral);
  expect(f.face.Speak).toBeGreaterThan(0.4);
  expect(f.face.Chin).toBe(f.face.Speak);
  expect(f.available).not.toContain("rub_eyes");
  expect(d.cue({ name: "sip_tea" }, 0.8)).toBe(false);
  expect(d.sample(1, { ...neutral, accessories: { lollipop: true } }).face.Speak).toBe(0);
  expect(d.sample(4, neutral).available).toContain("sip_tea");
  expect(d.cue({ name: "sip_tea" }, 4)).toBe(true);
  expect(d.cue({ name: "awestruck" }, 4.2)).toBe(false);
});
