import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { resolve } from "node:path";
import { expect, it } from "vitest";
import { Director } from "./director";
import { handCues } from "./expressions";
import { neutral } from "./catalogue";
import { rim } from "./teacup";
import { Mixer, bindChin, position, decode, skinTransform } from "./mixer";
import { bindPonyTip } from "./hair";
import { validate, type Bundle } from "./renderer";

const path = resolve("../app/core/persona/models/aiko/aiko.json.gz");
it("keeps speech on the lip rim with only a small follow-through at the chin", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const original = decode(rig.meshes.find((m) => m.name === "Face | jaw, cheeks, nose")!.v);
  const fitted = original.slice();
  bindChin(fitted, rig);
  const m = new Mixer(rig);
  const d = new Director(neutral);
  const f = d.sample(0, { ...neutral, speaking: true, amplitude: 1 });
  const open = m.evaluate(f).palette;
  const closed = m.evaluate({ ...f, face: { ...f.face, Speak: 0, Chin: 0 } }).palette;
  // Measure the actual skinned vertices with the head held at the same angle.
  let chin = 0,
    rim = 0;
  for (let i = 0; i < original.length; i += 17) {
    const [x, y, z] = original.subarray(i, i + 3);
    if (Math.abs(x) > 0.002) continue;
    const tip = z < 1.59 && y < -0.08;
    // The upper and lower rims meet here. Only the lower rim follows the jaw.
    const lip =
      Math.abs(z - 1.629) < 0.0007 && y < -0.103 && original[i + 8] === rig.joints.jaw.index;
    if (!tip && !lip) continue;
    const at = (pose: Float32Array, base: Float32Array) =>
      position(skinTransform(pose, base, i), [x, y, z]);
    const rest = at(closed, original);
    const travel = (base: Float32Array) => Math.hypot(...at(open, base).map((v, k) => v - rest[k]));
    expect(travel(original)).toBeGreaterThan(0.015);
    if (tip) {
      expect(travel(fitted) / travel(original)).toBeCloseTo(0.18, 2);
      chin++;
    } else {
      expect(travel(fitted)).toBeCloseTo(travel(original), 6);
      rim++;
    }
  }
  expect(chin).toBeGreaterThan(0);
  expect(rim).toBeGreaterThan(0);
});

it("anchors both resting hands on the crossed thighs while the torso moves", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const m = new Mixer(rig);
  for (const outfit of ["day", "pajamas"] as const) {
    const ctx = { ...neutral, outfit, pinned: "sit_crossed" as const };
    const d = new Director(ctx, () => 0.5);
    d.sample(0, ctx);
    for (let i = 0; i < 36; i++) {
      const frame = d.sample(7 + i / 6, {
        ...ctx,
        reaction: i < 18 ? "neutral" : "excited",
        gaze: [Math.sin(i / 6), 0.4],
      });
      expect(frame.current).toBe("sit_crossed");
      const { palette } = m.evaluate(frame);
      // Wrist centers measured with the palm and glove on the fitted mesh.
      for (const [side, x, y, z] of [
        [".L", 0.236, -0.155, outfit === "day" ? 1.15 : 1.153],
        [".R", -0.212, -0.167, 1.132],
      ] as const) {
        const joint = rig.joints["hand" + side];
        const at = position(palette.subarray(joint.index * 8, joint.index * 8 + 8), joint.pivot);
        expect(Math.hypot(at[0] - x, at[1] - y, at[2] - z)).toBeLessThan(0.001);
      }
    }
  }
});

it("shares the lower ponytail with a runtime tip while the tie stays attached", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const base = decode(rig.meshes.find((m) => m.name === "Pony | 1")!.v);
  bindPonyTip(base, rig);
  let split = 0,
    pinned = 0;
  for (let i = 0; i < base.length; i += 17) {
    if (base[i + 2] > 1.74 && base[i + 12] === 1) pinned++;
    if (base[i + 13]) {
      expect(base[i + 9]).toBe(rig.bones.length + 1);
      expect(base[i + 12] + base[i + 13]).toBeCloseTo(1);
      split++;
    }
  }
  expect(pinned).toBeGreaterThan(0);
  expect(split).toBeGreaterThan(0);
});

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

it("keeps speech strokes continuous through lift, emphasis and interrupted release", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const m = new Mixer(rig);
  const gap = (a: number[], b: number[]) => Math.hypot(...a.map((v, i) => v - b[i]));
  for (const pose of ["stand", "sit", "sit_crossed"]) {
    let roll = 0.5;
    const d = new Director(neutral, () => roll);
    d.sample(0, neutral);
    if (pose !== "stand") d.cue({ name: pose }, 0);
    d.sample(8, neutral);
    let time = 8;
    const cases = [
      "Really?",
      "Thank you.",
      "Look!",
      "Take your time.",
      "First we go left.",
      "Either first or second.",
    ];
    // Exercise both lead hands without relying on alternating strokes.
    for (const [index, speechText] of [...cases, ...cases].entries()) {
      roll = index < cases.length ? 0.5 : 0.1;
      const previous = new Map<string, number[]>();
      let step = 0,
        where = "";
      const start = time;
      for (let i = 0; i < 150; i++) {
        time = start + i / 60;
        const f = d.sample(
          time,
          i < 65
            ? {
                ...neutral,
                speechText,
                speaking: true,
                amplitude: 0.39 + 0.35 * Math.sin(16 * time),
                reaction: speechText === "Look!" ? "excited" : "neutral",
              }
            : neutral,
        );
        if (i === 50) expect(Math.max(...f.gesture!.lift)).toBeGreaterThan(0.96);
        const { palette } = m.evaluate(f);
        for (const side of [".L", ".R"]) {
          for (const name of ["hand", "Index3", "Little3", "Thumb3", "forearm"]) {
            const id = name + side;
            const joint = rig.joints[id];
            const pt = position(
              palette.subarray(8 * joint.index, 8 * joint.index + 8),
              joint.pivot,
            );
            if (i) {
              const delta = gap(pt, previous.get(id)!);
              if (delta > step) {
                step = delta;
                where = id + " " + i;
              }
            }
            previous.set(id, pt);
          }
        }
      }
      expect.soft(step, pose + " " + speechText + " " + where).toBeLessThan(0.045);
    }
  }
}, 25000);

it("keeps the indicated finger extended and the wrists continuous across everyday gestures", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const m = new Mixer(rig);
  for (const pose of ["stand", "sit", "sit_crossed"]) {
    for (const { cue } of Object.values(handCues)) {
      for (const interrupt of [false, true]) {
        const d = new Director(neutral, () => 0.5);
        d.sample(0, neutral);
        if (pose !== "stand") d.cue({ name: pose }, 0);
        d.sample(7, neutral);
        expect(d.cue({ name: cue }, 7)).toBe(true);
        const prev = new Map<string, number[]>();
        let step = 0,
          where = "";
        for (let i = 0; i <= 225; i++) {
          const t = 7 + i / 60;
          if (interrupt && i === 65) d.cue({ name: "side_eye" }, t);
          const f = d.sample(t, neutral);
          const { palette } = m.evaluate(f);
          const at = (id: string) => {
            const { index, pivot } = rig.joints[id];
            return position(palette.subarray(index * 8, index * 8 + 8), pivot);
          };
          if (i === 60) {
            expect(f.handAccent).toBeGreaterThan(0.95);
            if (cue === "aha")
              expect(at("Index3.R")[2] - at("Middle3.R")[2]).toBeGreaterThan(0.045);
            if (cue === "little_shrug")
              expect(at("hand.L")[0] - at("hand.R")[0]).toBeGreaterThan(0.54);
            if (cue === "peace_sign") {
              expect(at("Index3.L")[2] - at("Ring3.L")[2]).toBeGreaterThan(0.035);
              expect(at("Middle3.L")[2] - at("Ring3.L")[2]).toBeGreaterThan(0.035);
              expect(at("Middle3.L")[0] - at("Index3.L")[0]).toBeGreaterThan(0.032);
            }
            if (cue === "pinky_promise") {
              expect(at("Little3.L")[2] - at("Ring3.L")[2]).toBeGreaterThan(0.016);
              expect(at("hand.L")[1]).toBeLessThan(at("chest")[1] - 0.23);
            }
            if (cue === "grateful") expect(Math.abs(at("Index3.R")[0])).toBeLessThan(0.09);
            if (cue === "gentle_no")
              expect(at("Little3.L")[2] - at("hand.L")[2]).toBeGreaterThan(0.08);
            if (cue === "cheer_on")
              expect(at("hand.L")[2] - at("forearm.L")[2]).toBeGreaterThan(0.1);
          }
          for (const side of [".L", ".R"])
            for (const bone of ["forearm", "hand", "Index3", "Thumb3", "Little3"]) {
              const id = bone + side,
                point = at(id);
              if (i) {
                const distance = Math.hypot(...point.map((v, k) => v - prev.get(id)![k]));
                if (distance > step || !Number.isFinite(distance)) {
                  step = distance;
                  where = id + " " + i;
                }
              }
              prev.set(id, point);
            }
        }
        expect
          .soft(step, pose + " " + cue + " " + where + (interrupt ? " interrupted" : ""))
          .toBeLessThan(0.045);
      }
    }
  }
}, 30000);

it("tracks the moving chin and releases smoothly into speech in every seat", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const m = new Mixer(rig);
  for (const pose of ["stand", "sit", "sit_crossed"]) {
    const d = new Director(neutral, () => 0.5);
    d.sample(0, neutral);
    if (pose !== "stand") d.cue({ name: pose }, 0);
    d.sample(7, neutral);
    let prev: number[] | undefined;
    let worst = 0,
      where = 0;
    for (let i = 0; i < 350; i++) {
      const t = i / 60;
      const ctx =
        t < 1
          ? { ...neutral, voice: "listening", hearing: true }
          : t < 4.5
            ? { ...neutral, thinking: true }
            : { ...neutral, speaking: true, amplitude: 0.41 };
      const f = d.sample(7 + t, ctx);
      const { palette } = m.evaluate(f);
      const at = (name: string, point = rig.joints[name].pivot) => {
        const j = rig.joints[name].index * 8;
        return position(palette.subarray(j, j + 8), point);
      };
      const finger = at("Index3.R");
      if (prev) {
        const step = Math.hypot(...finger.map((v, k) => v - prev![k]));
        if (step > worst) {
          worst = step;
          where = i;
        }
      }
      prev = finger;
      if (i === 203 || i === 266) {
        expect(f.turn.ponder).toBe(1);
        const chin = at("head", [-0.022, -0.084, 1.604]);
        expect(Math.hypot(...finger.map((v, k) => v - chin[k]))).toBeLessThan(0.038);
      }
    }
    expect.soft(worst, pose + " " + where).toBeLessThan(0.045);
  }
}, 15000);

it("keeps the ears and tail connected during seated and standing mood changes", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const m = new Mixer(rig);
  for (const pose of ["stand", "sit", "sit_crossed"]) {
    const d = new Director(neutral, () => 0.5);
    d.sample(0, neutral);
    if (pose !== "stand") d.cue({ name: pose }, 0);
    d.sample(7, neutral);
    let previous: number[] | undefined;
    let worst = 0,
      gap = 0,
      minZ = 2,
      maxZ = 0,
      minX = 2,
      maxX = -2;
    for (let i = 0; i < 480; i++) {
      const now = 8 + i / 60;
      if (i === 90) d.cue({ name: "tail_wag_fast" }, now);
      if (i === 124) d.cue({ name: "tail_flick" }, now);
      if (i === 163) d.cue({ name: "ear_wiggle" }, now);
      const f = d.sample(now, {
        ...neutral,
        arousal: 1,
        valence: i < 250 ? 1 : -1,
        reaction: i < 250 ? "excited" : "angry",
      });
      const { palette } = m.evaluate(f);
      const at = (joint: string, pt = rig.joints[joint].pivot) => {
        const id = rig.joints[joint].index * 8;
        return position(palette.subarray(id, id + 8), pt);
      };
      const tip = at("tail.5", [-0.34, 0.12, 0.53]);
      if (previous) worst = Math.max(worst, Math.hypot(...tip.map((v, k) => v - previous![k])));
      previous = tip;
      minZ = Math.min(minZ, tip[2]);
      maxZ = Math.max(maxZ, tip[2]);
      minX = Math.min(minX, tip[0]);
      maxX = Math.max(maxX, tip[0]);
      for (const chain of [
        ["tail.0", "tail.1", "tail.2", "tail.3", "tail.4", "tail.5"],
        ["ear.L", "ear.lower.L", "ear.upper.L", "ear.tip.L"],
        ["ear.R", "ear.lower.R", "ear.upper.R", "ear.tip.R"],
      ]) {
        for (let k = 1; k < chain.length; k++) {
          const joint = chain[k],
            end = at(chain[k - 1], rig.joints[joint].pivot);
          gap = Math.max(gap, Math.hypot(...at(joint).map((v, i) => v - end[i])));
        }
      }
    }
    // Seated wagging stays mostly horizontal. The standing pose can lift
    // the tip further without crossing the legs.
    expect.soft(maxX - minX, pose).toBeGreaterThan(0.05);
    expect.soft(maxZ - minZ, pose).toBeLessThan(pose === "stand" ? 0.46 : 0.075);
    expect.soft(worst, pose).toBeLessThan(0.065);
    expect.soft(gap, pose).toBeLessThan(0.0001);
  }
}, 15000);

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
      if (!f.route && f.current === "sit_crossed") {
        // Both feet turn out. The outer ankle stays close without pushing
        // its cuff through the inner shin or the heel into the cushion.
        const ankle = at(p, foot);
        const toes = at(p, "toes" + side);
        if (side === ".L") {
          expect(ankle[1]).toBeGreaterThan(-0.54);
          expect(ankle[1]).toBeLessThan(-0.5);
          expect(ankle[0] - toes[0]).toBeGreaterThan(0.09);
        } else {
          expect(ankle[1]).toBeLessThan(-0.27);
          expect(toes[0] - ankle[0]).toBeGreaterThan(0.09);
        }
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
