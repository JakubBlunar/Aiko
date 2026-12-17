import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { resolve } from "node:path";
import { expect, it } from "vitest";
import { Director } from "./director";
import { neutral } from "./catalogue";
import { rim } from "./teacup";
import { Mixer, position } from "./mixer";
import { validate, type Bundle } from "./renderer";

const path = resolve("../app/core/persona/models/aiko/aiko.json.gz");
it("maintains arm lengths in the installed rig through transitions and IK", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  validate(rig);
  const d = new Director(neutral, () => 0.5),
    m = new Mixer(rig);
  let maxError = 0;
  const dist = (a: number[], b: number[]) => Math.hypot(...a.map((v, k) => v - b[k]));
  function check(t: number) {
    const f = d.sample(t, neutral);
    const { palette } = m.evaluate(f);
    if (!palette.every(Number.isFinite)) throw Error("Non-finite pose at " + t);
    for (const side of [".L", ".R"]) {
      const joints = ["upper_arm", "forearm", "hand"].map((k) => rig.joints[k + side]);
      const pts = joints.map((j) =>
        position(palette.subarray(8 * j.index, 8 * j.index + 8), j.pivot),
      );
      for (let i = 1; i < 3; i++) {
        const error = Math.abs(
          dist(pts[i - 1], pts[i]) - dist(joints[i - 1].pivot, joints[i].pivot),
        );
        maxError = Math.max(error, maxError);
      }
    }
  }
  check(0);
  let start = 0;
  for (const [name, duration] of [
    ["wave", 5],
    ["stretch", 6],
    ["sip_tea", 8],
    ["giggle", 3],
    ["rub_eyes", 4],
    ["sit", 3],
    ["rest_chin", 5],
    ["wave", 5],
    ["hold_book", 17],
    ["sit_crossed", 4],
    ["rub_eyes", 4],
    ["rest_chin", 5],
    ["stand", 6],
    ["crossed_arms", 3],
  ] as const) {
    expect(d.cue({ name }, start), name).toBe(true);
    for (let i = 1; i <= duration * 24; i++) check(start + i / 24);
    start += duration;
  }
  console.log("Maximum arm segment error (mm)", maxError * 1000);
  expect(maxError).toBeLessThan(0.004);
}, 20000);

it("keeps the cup's rim and both hands attached while sipping in all poses", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const m = new Mixer(rig);
  const gap = (a: number[], b: number[]) => Math.hypot(...a.map((v, i) => v - b[i]));
  for (const pose of ["stand", "sit", "sit_crossed"]) {
    const d = new Director(neutral, () => 0.5);
    d.sample(0, neutral);
    if (pose !== "stand") d.cue({ name: pose }, 0);
    d.sample(8, neutral);
    const previous = new Map<string, number[]>();
    let maxStep = 0,
      where = "";
    for (const [name, start, count] of [
      ["sip_tea", 8, 460],
      ["giggle", 16, 180],
    ] as const) {
      expect(d.cue({ name }, start)).toBe(true);
      for (let i = 0; i <= count; i++) {
        const f = d.sample(start + i / 60, neutral);
        const { palette: p } = m.evaluate(f);
        const bone = (id: string) =>
          p.subarray(8 * rig.joints[id].index, 8 * rig.joints[id].index + 8);
        const at = (id: string) => position(bone(id), rig.joints[id].pivot);
        const cup = p.slice(-8);
        if (f.interaction.sip === 1)
          expect(gap(position(cup, rim), position(bone("head"), [0, -0.108, 1.626]))).toBeLessThan(
            0.001,
          );
        for (const s of [-1, 1]) {
          const side = s === 1 ? ".L" : ".R";
          if (f.interaction.cup === 1) {
            expect(gap(at("hand" + side), position(cup, [s * 0.088, 0.046, -0.034]))).toBeLessThan(
              0.003,
            );
          }
          for (const k of ["hand", "forearm", "Index3", "Middle3", "Thumb3"]) {
            const id = k + side,
              v = at(id);
            if (i && previous.has(id)) {
              const step = gap(v, previous.get(id)!);
              if (step > maxStep) {
                maxStep = step;
                where = name + " " + id + " " + i;
              }
            }
            previous.set(id, v);
          }
        }
      }
    }
    expect(maxStep, pose + " " + where).toBeLessThan(0.06);
  }
}, 20000);

it("counterbalances through both knees while preserving authored foot contact", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const d = new Director(neutral, () => 0.5),
    m = new Mixer(rig);
  const at = (p: Float32Array, name: string, pivot = rig.joints[name].pivot) => {
    const i = 8 * rig.joints[name].index;
    return position(p.subarray(i, i + 8), pivot);
  };
  const gap = (a: number[], b: number[]) => Math.hypot(...a.map((v, i) => v - b[i]));
  let maxSeam = 0,
    maxFoot = 0;
  for (let i = 0; i < 336; i++) {
    const t = i / 24;
    if (i === 72) expect(d.cue({ name: "sit_crossed" }, t)).toBe(true);
    if (i === 204) expect(d.cue({ name: "stand" }, t)).toBe(true);
    const f = d.sample(t, { ...neutral, gaze: [i < 36 ? 1 : -1, Math.sin(t * 3)] });
    const p = m.evaluate(f).palette,
      base = m.evaluate({ ...f, balance: [0, 0] }).palette;
    if (!p.every(Number.isFinite)) throw Error("Bad gaze pose " + i);
    for (const side of [".L", ".R"]) {
      const thigh = "thigh" + side,
        shin = "shin" + side,
        foot = "foot" + side;
      for (const name of [foot, "toes" + side]) {
        maxFoot = Math.max(maxFoot, gap(at(p, name), at(base, name)));
      }
      for (const [a, b] of [
        [thigh, shin],
        [shin, foot],
        [thigh, "knee" + side],
      ]) {
        const err = (pose: Float32Array) => gap(at(pose, a, rig.joints[b].pivot), at(pose, b));
        maxSeam = Math.max(maxSeam, err(p) - err(base));
      }
      if (i === 32) {
        expect(at(p, "hips")[0] - at(base, "hips")[0]).toBeLessThan(-0.018);
        expect(at(p, shin)[0] - at(base, shin)[0]).toBeLessThan(-0.008);
        expect(at(p, "neck")[0]).toBeGreaterThan(0);
      }
    }
  }
  console.log("Additional joint gap and foot displacement (mm)", maxSeam * 1000, maxFoot * 1000);
  expect(maxFoot).toBeLessThan(0.00001);
  expect(maxSeam).toBeLessThan(0.0005);
}, 20000);
it("keeps the standing wrist close and the elbow connected through lift, contact and release", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const m = new Mixer(rig);
  const d = new Director(neutral, () => 0);
  d.sample(0, neutral);
  const dist = (a: number[], b: number[]) => Math.hypot(...a.map((v, k) => v - b[k]));
  let step = 0,
    gap = 0;
  for (const [side, start] of [
    [".L", 9],
    [".R", 37],
  ] as const) {
    let previous: number[] | undefined;
    for (let i = 0; i <= 192; i++) {
      const t = start + i / 24;
      const frame = d.sample(t, { ...neutral, gaze: [0.85 * Math.sin(i / 30), 0.3] });
      const { palette } = m.evaluate(frame);
      const at = (joint: string, point = rig.joints[joint].pivot) => {
        const id = rig.joints[joint].index * 8;
        return position(palette.subarray(id, id + 8), point);
      };
      const elbow = at("forearm" + side);
      const wrist = at("hand" + side);
      gap = Math.max(
        gap,
        dist(elbow, at("elbow" + side)),
        dist(elbow, at("upper_arm" + side, rig.joints["forearm" + side].pivot)),
      );
      if (previous) step = Math.max(step, dist(previous, wrist));
      previous = wrist;
      if (i === 0) expect(Math.abs(wrist[0] - at("hips")[0])).toBeLessThan(0.235);
      if (i === 96) {
        expect(Math.abs(frame.handOnHip)).toBe(1);
        expect(dist(wrist, at("hips", [side === ".L" ? 0.17 : -0.17, -0.056, 1.164]))).toBeLessThan(
          0.001,
        );
      }
    }
  }
  console.log("Elbow gap and largest wrist step at 24 fps (mm)", gap * 1000, step * 1000);
  expect(gap).toBeLessThan(0.0005);
  expect(step).toBeLessThan(0.025);
}, 20000);

it("keeps the knuckles near the eyelids and fingers outside the printed covers", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const m = new Mixer(rig);
  const dist = (a: number[], b: number[]) => Math.hypot(...a.map((v, i) => v - b[i]));
  let maxJump = 0;
  for (const pose of ["stand", "sit", "sit_crossed"]) {
    const d = new Director(neutral, () => 0.5);
    d.sample(0, neutral);
    if (pose !== "stand") d.cue({ name: pose }, 0);
    d.sample(8, neutral);
    expect(d.cue({ name: "rub_eyes" }, 8)).toBe(true);
    const prev = new Map<string, number[]>();
    for (let i = 0; i <= 240; i++) {
      const f = d.sample(8 + i / 60, neutral);
      const { palette: p } = m.evaluate(f);
      for (const [k, s] of [1, -1].entries()) {
        const side = s === 1 ? ".L" : ".R";
        for (const name of ["forearm", "hand", "Index3", "Middle1"]) {
          const id = name + side,
            j = rig.joints[id];
          const v = position(p.subarray(j.index * 8, j.index * 8 + 8), j.pivot);
          if (prev.has(id)) maxJump = Math.max(maxJump, dist(v, prev.get(id)!));
          prev.set(id, v);
          if (name === "Middle1" && f.rub[k] === 1) {
            const h = rig.joints.head.index * 8;
            expect(
              dist(v, position(p.subarray(h, h + 8), [s * 0.046, -0.091, 1.685])),
            ).toBeLessThan(0.027);
            expect(f.blink[k]).toBe(1);
          }
        }
      }
    }
    expect(d.cue({ name: "hold_book" }, 12)).toBe(true);
    const { palette: p } = m.evaluate(d.sample(14, neutral));
    const book = p.slice(-8);
    for (const s of [-1, 1]) {
      const j = rig.joints["Middle3" + (s === 1 ? ".L" : ".R")];
      const finger = position(p.subarray(j.index * 8, j.index * 8 + 8), j.pivot);
      const cover = position(book, [s * 0.094, 0.034, -0.041]);
      expect(dist(finger, cover)).toBeLessThan(0.022);
      expect(dist(finger, position(book, [s * 0.094, 0.055, -0.041]))).toBeGreaterThan(0.023);
    }
  }
  expect(maxJump).toBeLessThan(0.06);
}, 20000);

it("reaches above both ears without flipping the wrists during a stretch", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const m = new Mixer(rig);
  for (const pose of ["stand", "sit", "sit_crossed"]) {
    const d = new Director(neutral, () => 0.5);
    d.sample(0, neutral);
    if (pose !== "stand") d.cue({ name: pose }, 0);
    d.sample(8, neutral);
    expect(d.cue({ name: "stretch" }, 8)).toBe(true);
    const prev = new Map<string, number[]>();
    let maxJump = 0,
      where = "";
    for (let i = 0; i <= 342; i++) {
      const f = d.sample(8 + i / 60, neutral);
      const { palette: p } = m.evaluate(f);
      for (const s of [".L", ".R"]) {
        for (const name of ["forearm", "hand", "Index3", "Little3", "Thumb3"]) {
          const id = name + s,
            j = rig.joints[id];
          const v = position(p.subarray(j.index * 8, j.index * 8 + 8), j.pivot);
          const old = prev.get(id);
          if (old) {
            const step = Math.hypot(...v.map((x, k) => x - old[k]));
            if (step > maxJump) {
              maxJump = step;
              where = id + " " + i;
            }
          }
          prev.set(id, v);
          if (name === "hand" && i === 130) {
            const shoulder = rig.joints["upper_arm" + s];
            const origin = position(
              p.subarray(8 * shoulder.index, 8 * shoulder.index + 8),
              shoulder.pivot,
            );
            expect(v[2] - origin[2]).toBeGreaterThan(0.25);
          }
        }
      }
    }
    expect(maxJump, pose + " " + where).toBeLessThan(0.06);
  }
}, 20000);
