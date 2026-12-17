import { describe, expect, it } from "vitest";
import { Director } from "./director";
import { facialCues, legacyExpressions, neutral, overlays, seats } from "./catalogue";
import { reportActions, update } from "./display";
import { interpolate } from "./mixer";

function rig() {
  const d = new Director(neutral, () => 0);
  d.sample(0, neutral);
  return d;
}

describe("native motion control", () => {
  it("takes every route, lands before reversing and honours locks", () => {
    for (const from of seats)
      for (const to of seats) {
        const d = rig();
        d.cue({ name: from }, 0);
        expect(d.sample(6, neutral).current).toBe(from);
        expect(d.cue({ name: to }, 6)).toBe(from !== to);
        expect(d.sample(12, neutral).current).toBe(to);
      }
    const d = rig();
    d.cue({ name: "sit_crossed" }, 0);
    expect(d.sample(1, neutral).route?.index).toBe(0);
    d.cue({ name: "stand" }, 1);
    expect(d.sample(2.4, neutral).route?.index).toBe(3);
    expect(d.sample(6, neutral).route).toBeNull();
    expect(d.sample(7, { ...neutral, pinned: "sit", reduced: true }).available).toEqual([
      "wave",
      "rest_chin",
      ...facialCues,
    ]);
    expect(d.cue({ name: "stand" }, 7)).toBe(false);
    expect(d.sample(9, { ...neutral, seatAvailable: false, reduced: true }).available).toEqual([
      "wave",
      ...facialCues,
    ]);
  });
  it("chooses comfortable seating only when free and yields to a reader", () => {
    const d = rig();
    d.cue({ name: "sit" }, 0);
    const reading = { ...neutral, activity: "reading" };
    expect(d.sample(36, reading).available).not.toContain("wave");
    expect(d.sample(37, reading).destination).toBe("sit");
    expect(d.sample(72, neutral).destination).toBe("sit_crossed");
    expect(d.sample(77, neutral).available).toContain("rest_chin");
    d.cue({ name: "rest_chin" }, 77);
    expect(d.sample(78, neutral).chin).toBeGreaterThan(0.9);
    expect(d.sample(79, reading).chin).toBeLessThan(0.02);
  });
  it("releases conflicting hands, expired gestures and the jaw", () => {
    const d = rig();
    expect(d.cue({ name: "rest_chin" }, 0)).toBe(false);
    expect(d.cue({ name: "wave" }, 0)).toBe(true);
    d.cue({ name: "crossed_arms", duration: 2 }, 1);
    expect(d.sample(1.3, neutral).arm).toBeUndefined();
    expect(d.cue({ name: "wave" }, 1.4)).toBe(false);
    expect(d.sample(4, neutral).available).toContain("wave");
    d.cue({ name: "grin" }, 4);
    const f = d.sample(4.2, { ...neutral, speaking: true, amplitude: 0.5 });
    expect(f.face.Speak).toBeGreaterThan(0.5);
    expect(f.face.Grin).toBe(0);
    expect(d.sample(4.5, neutral).face.Grin).toBe(0);
    expect(d.sample(6, neutral).active).toEqual([]);
  });
  it("accepts every installed cue and rejects inherited properties, stale pulses and priority inversion", () => {
    const d = rig();
    expect(overlays).toHaveLength(22);
    for (const name of overlays) expect(d.cue({ name }, 1)).toBe(true);
    for (const [name, target] of Object.entries(legacyExpressions)) {
      d.preview(name);
      expect(d.sample(2, neutral).expression).toBe(target);
    }
    d.preview("");
    expect(d.cue({ name: "constructor" }, 2)).toBe(false);
    expect(d.cue({ name: "bow" }, 2)).toBe(true);
    expect(d.cue({ name: "nod", priority: "idle" }, 2.1)).toBe(false);
    d.suspend();
    const f = d.sample(3, neutral);
    expect(f.motion).toBeUndefined();
    expect(f.active).toEqual([]);
  });
  it("composes gaze, speech, reach and secondary motion with sleep taking precedence", () => {
    const d = rig();
    d.touch(8, 1, 0);
    d.backchannel("surprise", 0);
    const f = d.sample(0.5, { ...neutral, gaze: [0.9, -0.6] });
    expect(f.face.Question).toBeGreaterThan(0.5);
    expect(f.hair.locks[0].end[1]).toBeGreaterThan(0);
    expect(f.body[0]).toBeGreaterThan(6);
    const sleep = d.sample(2.5, { ...neutral, sleep: "asleep", amplitude: 0.8 });
    expect(sleep.face.Speak).toBe(0);
    expect(sleep.blink[0]).toBeGreaterThan(0.95);
    expect(sleep.available).toEqual([]);
  });
  it("leads with the eyes, then turns the shoulders and settles into a weight shift", () => {
    const d = rig();
    const center = { ...neutral, gaze: [0, 0] as [number, number] };
    const right = { ...neutral, gaze: [1, 0] as [number, number] };
    d.sample(0, center);
    const glance = d.sample(0.1, right);
    expect(glance.eyes[0]).toBeGreaterThan(0.5);
    expect(glance.head[2] / 10).toBeGreaterThan(glance.body[2] / 5.6);
    expect(glance.balance[0]).toBeLessThan(0.01);
    const settled = d.sample(2, right);
    expect(settled.balance[0]).toBeGreaterThan(0.95);
    expect(settled.spine[2]).toBeGreaterThan(3);
    const back = d.sample(4, center);
    expect(Math.abs(back.balance[0])).toBeLessThan(0.01);
    expect(Math.abs(d.sample(6, { ...right, gaze: [0.08, 0] }).balance[0])).toBeLessThan(0.001);
    expect(d.sample(8, { ...right, reduced: true }).balance[0]).toBe(0);
    expect(d.sample(10, { ...right, sleep: "asleep" }).balance[0]).toBeLessThan(0.01);
  });
  it("yields the legs to the seat clips without a jump at either end", () => {
    const d = rig(),
      right = { ...neutral, gaze: [1, 0] as [number, number] };
    d.sample(0, right);
    d.cue({ name: "sit" }, 2);
    expect(d.sample(2, right).balance[0]).toBeGreaterThan(0.98);
    expect(d.sample(2 + 5 / 24, right).balance[0]).toBeCloseTo(0.5, 2);
    expect(d.sample(2.5, right).balance[0]).toBe(0);
    const seated = d.sample(5, right);
    expect(seated.balance[0]).toBe(0);
    expect(seated.spine[2]).toBeGreaterThan(1);
    d.cue({ name: "stand" }, 5);
    expect(d.sample(6, right).balance[0]).toBe(0);
    expect(d.sample(7 - 5 / 24, right).balance[0]).toBeCloseTo(0.5, 2);
    expect(d.sample(7, right).balance[0]).toBeGreaterThan(0.98);
  });
  it("rests alternate hands on the hip only after quiet standing", () => {
    const d = rig();
    expect(d.sample(9, neutral).handOnHip).toBe(0);
    expect(d.sample(10.625, neutral).handOnHip).toBeCloseTo(0.5);
    expect(d.sample(12, neutral).handOnHip).toBe(1);
    expect(d.sample(15.3, neutral).handOnHip).toBeCloseTo(0.5);
    expect(d.sample(16, neutral).handOnHip).toBeCloseTo(0, 1);
    expect(d.sample(40, neutral).handOnHip).toBe(-1);
    expect(d.cue({ name: "wave" }, 40)).toBe(true);
    expect(d.sample(40.2, neutral).handOnHip).toBeCloseTo(-0.35, 1);
    expect(d.sample(41.8, neutral).waveBlend).toBe(1);
    expect(d.sample(42, neutral).handOnHip).toBe(0);
    d.suspend();
    expect(d.sample(50, neutral).handOnHip).toBe(0);
  });
  it("yields the hip pose to other activities and recovers after touch", () => {
    for (const override of [
      { activity: "reading" },
      { sleep: "asleep" },
      { speaking: true },
      { reduced: true },
      { composing: true },
      { reaction: "excited" },
      { accessories: { crossed_arms: true } },
      { posture: "seated" },
    ]) {
      const d = rig();
      d.sample(8, { ...neutral, ...override });
      expect(d.sample(12, { ...neutral, ...override }).handOnHip).toBe(0);
    }
    const d = rig();
    d.touch(5, 1, 1);
    d.sample(1, neutral);
    d.sample(2, neutral);
    expect(d.sample(14, neutral).handOnHip).toBe(1);
  });
  it("chooses the short rotation arc for equivalent opposite quaternion signs", () => {
    const a = [0, 0, 0, 1, 0.1, 0.2, 0.3, 0];
    expect(
      interpolate(
        a,
        a.map((v) => -v),
        0.5,
      ),
    ).toEqual(a);
  });
  it("sends a current menu once per socket and retracts it on fallback", () => {
    const reports: string[] = [];
    const socket = { readyState: 1, send: (m: string) => reports.push(m) };
    const stop = reportActions(socket);
    update({ ready: true, available: ["wave"] });
    update({ available: ["wave"] });
    stop();
    const reconnect = reportActions(socket);
    update({ ready: false, available: [] });
    reconnect();
    expect(reports.map((m) => JSON.parse(m).actions)).toEqual([["wave"], ["wave"], []]);
  });
});
