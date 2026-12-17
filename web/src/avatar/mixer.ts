import { coverWidth, coverRise } from "./book";
import { rim, sipAngle } from "./teacup";
import { ease, seats } from "./catalogue";
import { handAccents, handCues, type HandAccent } from "./expressions";
import type { Frame } from "./director";

type Vec = number[] | Float32Array;
type Grip =
  | "fist"
  | "book"
  | "cup"
  | "smile"
  | "speech"
  | "point"
  | "cheer"
  | "peace"
  | "promise"
  | "ponder"
  | "palm";
type Joint = { index: number; pivot: number[]; chain: number[] };
type Key = [string, number[]];
type Loops = Record<string, Key[]>;
export interface Rig {
  bones: string[];
  joints: Record<string, Joint>;
  keys: string[];
  idles: Loops;
  folded: string;
  seats: { idles: Loops }[];
  routes: [string, number[], number[]][][];
  motion: Key[];
  jaw: { pivot: number[]; travel: number };
}
export function bytes(s: string) {
  const text = atob(s);
  const buffer = new Uint8Array(text.length);
  for (let i = 0; i < text.length; i++) buffer[i] = text.charCodeAt(i);
  return buffer.buffer;
}
export const decode = (s: string) => new Float32Array(bytes(s));
function product([x, y, z, w]: Vec, [a, b, c, d]: Vec) {
  return [
    w * a + x * d + y * c - z * b,
    w * b + y * d + z * a - x * c,
    w * c + z * d + x * b - y * a,
    w * d - x * a - y * b - z * c,
  ];
}
// The face has at most two influences (head and jaw). Split the existing
// jaw weight once at upload, leaving the lip rim and mouth interior intact.
export function bindChin(base: Float32Array, rig: Rig) {
  for (let i = 0; i < base.length; i += 17) {
    for (let k = 0; k < 2; k++) {
      if (base[i + 8 + k] !== rig.joints.jaw.index) continue;
      const weight = base[i + 12 + k] * ease((1.623 - base[i + 2]) / 0.034);
      if (!weight) continue;
      base[i + 12 + k] -= weight;
      base[i + 10] = rig.bones.length + 2;
      base[i + 14] = weight;
    }
  }
}

function setJaw(data: Rig, out: Float32Array, index: number, value: number) {
  const i = data.joints.head.index * 8,
    j = index * 8;
  const head = out.subarray(i, i + 4),
    dual = out.subarray(i + 4, i + 8);
  const [, y, z] = data.jaw.pivot,
    t = (value * data.jaw.travel) / 2,
    s = Math.sin(t),
    c = Math.cos(t);
  const turn = [s, 0, 0, c],
    shift = [0, z * s, -y * s, 0];
  const a = product(head, shift),
    b = product(dual, turn);
  out.set(product(head, turn), j);
  out.set(
    a.map((v, k) => v + b[k]),
    j + 4,
  );
}
// Rigid deltas keep the corrective surfaces from the sitting studies intact.
const conj = ([x, y, z, w]: Vec) => [-x, -y, -z, w];
function compose(a: Vec, b: Vec) {
  const ra = a.slice(0, 4),
    rb = b.slice(0, 4);
  const p = product(ra, b.slice(4)),
    q = product(a.slice(4), rb);
  return [...product(ra, rb), ...p.map((v, i) => v + q[i])];
}
const transform = (pose: Float32Array, index: number) => pose.subarray(8 * index, 8 * index + 8);
export const inverse = (b: Vec) => [...conj(b), ...conj(b.slice(4))];
function relative(a: Vec, b: Vec) {
  return compose(a, inverse(b));
}
export function position(bone: Vec, pivot: number[]) {
  const r = bone.slice(0, 4),
    p = product(product(r, [...pivot, 0]), conj(r));
  const t = product(bone.slice(4), conj(r));
  return p.slice(0, 3).map((a, i) => a + 2 * t[i]);
}
const subtract = (a: number[], b: number[]) => a.map((v, i) => v - b[i]);
const norm = (a: number[]) => Math.hypot(...a);
const unit = (a: number[]) => a.map((v) => v / (norm(a) || 1));
const dot = (a: number[], b: Vec) => a.reduce((s, v, i) => s + v * b[i], 0);
const cross = ([x, y, z]: number[], [a, b, c]: number[]) => [
  y * c - z * b,
  z * a - x * c,
  x * b - y * a,
];
const mix = (a: number[], b: number[], w: number) => a.map((x, i) => x + (b[i] - x) * w);
function rotate(pose: Float32Array, j: Joint, q: number[], shift?: number[]) {
  const [x, y, z] = position(transform(pose, j.index), j.pivot);
  const [u, v, w] = q;
  const delta = [...q, y * w - z * v, z * u - x * w, x * v - y * u, 0];
  if (shift) {
    const translation = product([...shift, 0], q);
    for (let i = 0; i < 4; i++) delta[4 + i] += translation[i] / 2;
  }
  for (const i of j.chain) pose.set(compose(delta, transform(pose, i)), 8 * i);
}
function turn(p: Float32Array, j: Joint, x: number, y: number, z: number, shift?: number[]) {
  const axis = (i: number, deg: number) => {
    const a = (deg * Math.PI) / 360,
      q = [0, 0, 0, Math.cos(a)];
    q[i] = Math.sin(a);
    return q;
  };
  rotate(p, j, product(axis(2, z), product(axis(0, x), axis(1, y))), shift);
}

export function interpolate(a: Vec, b: Vec, t: number) {
  const sign = dot(Array.from(a.slice(0, 4)), Array.from(b.slice(0, 4))) < 0 ? -1 : 1;
  const q = Array.from(a, (x, i) => x * (1 - t) + sign * b[i] * t);
  const mag = Math.hypot(...q.slice(0, 4));
  if (mag < 1e-6) throw Error("Invalid joint rotation");
  const n = q.map((x) => x / mag);
  const error = dot(n.slice(0, 4), n.slice(4));
  for (let i = 0; i < 4; i++) n[i + 4] -= error * n[i];
  return n;
}

// Match the shader's signed dual-quaternion blend at a bind vertex.
export function skinTransform(pose: Float32Array, base: Float32Array, start: number) {
  const reference = Array.from(transform(pose, base[start + 8]).subarray(0, 4));
  const q = new Array<number>(8).fill(0);
  for (let k = 0; k < 4; k++) {
    const weight = base[start + 12 + k];
    if (!weight) continue;
    const b = transform(pose, base[start + 8 + k]);
    const signed = dot(reference, b) < 0 ? -weight : weight;
    for (let i = 0; i < 8; i++) q[i] += signed * b[i];
  }
  const length = Math.hypot(...q.slice(0, 4));
  if (length < 1e-6) throw Error("Invalid vertex weights");
  return q.map((x) => x / length);
}

// Derive relative transforms from the exported absolute skinning palettes.
// Recompose parent first so a masked action follows the current torso.
export class Mixer {
  private parents: number[];
  private loops;
  private routes;
  private folded;
  private wave;
  constructor(private rig: Rig) {
    const read = (raw: string) => {
      const p = decode(raw);
      if (p.length !== rig.bones.length * 8 || !p.every(Number.isFinite)) throw Error("Bad pose");
      return p;
    };
    const joints = Object.values(rig.joints);
    this.parents = rig.bones.map((name, i) => {
      if (rig.joints[name]?.index !== i) throw Error("Incompatible skeleton");
      return (
        joints
          .filter((j) => j.index !== i && j.chain.includes(i))
          .sort((a, b) => a.chain.length - b.chain.length)[0]?.index ?? -1
      );
    });
    if (this.parents.some((p, i) => p >= i)) throw Error("Rig must be parent first");
    this.loops = [rig.idles, ...rig.seats.map((s) => s.idles)].map((loops) =>
      Object.fromEntries(
        Object.entries(loops).map(([k, frames]) => [
          k,
          frames.map(([x, face]) => ({ pose: read(x), face })),
        ]),
      ),
    );
    this.routes = rig.routes.map((list) =>
      list.map(([x, offset, fit]) => ({ pose: read(x), offset, fit })),
    );
    this.folded = read(rig.folded);
    this.wave = rig.motion.map(([x]) => read(x));
  }

  private blend(a: Float32Array, b: Float32Array, t: number, mask?: number[]) {
    if (!t) return a.slice();
    if (t === 1 && !mask) return b.slice();
    const out = a.slice();
    for (const [i, p] of this.parents.entries()) {
      if (mask && !mask.includes(i)) continue;
      const local = (frame: Float32Array) =>
        p < 0 ? transform(frame, i) : compose(inverse(transform(frame, p)), transform(frame, i));
      const q = interpolate(local(a), local(b), t);
      out.set(p < 0 ? q : compose(transform(out, p), q), i * 8);
    }
    return out;
  }

  private at(p: Float32Array, name: string) {
    const joint = this.rig.joints[name];
    return position(transform(p, joint.index), joint.pivot);
  }

  private aim(p: Float32Array, from: string, to: string, dest: number[]) {
    const start = this.at(p, from);
    const x = unit(subtract(this.at(p, to), start)),
      y = unit(subtract(dest, start));
    const q = unit([...cross(x, y), 1 + dot(x, y)]);
    if (norm(q) > 0.9) rotate(p, this.rig.joints[from], q);
  }

  // Solve the bend in the plane of the pole and carry the volume helper
  // halfway between the two changes in orientation.
  private bend(
    p: Float32Array,
    upper: string,
    lower: string,
    end: string,
    helper: string,
    target: number[],
    pole: number[],
    margin: number,
  ) {
    const j = this.rig.joints;
    const a = this.at(p, upper),
      b = this.at(p, lower),
      c = this.at(p, end);
    const l = norm(subtract(b, a)),
      m = norm(subtract(c, b));
    const v = subtract(target, a),
      u = unit(v);
    const d = Math.min(l + m - margin, Math.max(Math.abs(l - m) + margin, norm(v)));
    const side = unit(pole.map((x, i) => x - u[i] * dot(pole, u)));
    const along = (l * l - m * m + d * d) / (2 * d);
    const joint = a.map(
      (x, i) => x + u[i] * along + side[i] * Math.sqrt(Math.max(0, l * l - along * along)),
    );
    const beforeUpper = transform(p, j[upper].index).slice();
    const beforeLower = transform(p, j[lower].index).slice();
    const beforeHelper = transform(p, j[helper].index).slice();
    this.aim(p, upper, lower, joint);
    this.aim(p, lower, end, target);
    const upperDelta = relative(transform(p, j[upper].index), beforeUpper);
    const lowerDelta = relative(transform(p, j[lower].index), beforeLower);
    p.set(compose(interpolate(upperDelta, lowerDelta, 0.5), beforeHelper), 8 * j[helper].index);
  }

  // Solve the resting arms before gestures, so either hand can leave the lap
  // independently. The crossed thighs sit at different heights and angles.
  private restOnThigh(p: Float32Array, side: string, s: number, weight: number, pajamas: boolean) {
    const j = this.rig.joints,
      hand = j["hand" + side];
    const arm = "upper_arm" + side;
    const target = weight < 1 ? p.slice() : p;
    const wrist = s > 0 ? [0.236, -0.155, pajamas ? 1.153 : 1.15] : [-0.212, -0.167, 1.132];
    this.bend(
      target,
      arm,
      "forearm" + side,
      "hand" + side,
      "elbow" + side,
      wrist,
      [s * 0.42, 1, -0.6],
      0.002,
    );
    // Keep the palm aligned with the fabric while the shoulders breathe.
    const reference = transform(this.loops[2].Resting[0].pose, hand.index);
    rotate(target, hand, product(reference, conj(transform(target, hand.index))));
    turn(target, hand, -8, s > 0 ? -22 : 14, s > 0 ? -5 : 9);
    // Let the longer fingers drape down the inside slope of each thigh.
    turn(target, j["Index1" + side], s > 0 ? 17 : 12, 0, 0);
    turn(target, j["Index2" + side], 6, 0, 0);
    turn(target, j["Middle1" + side], s > 0 ? 9 : 6, 0, 0);
    if (weight < 1) p.set(this.blend(p, target, weight, j[arm].chain));
  }

  private seatedIdle(p: Float32Array, f: Frame, side: string, s: number) {
    const lap = f.moment.lap!;
    const j = this.rig.joints,
      upper = j["upper_arm" + side],
      hand = j["hand" + side];
    if (f.current === "sit" && lap.support) {
      // Hold the chair pose's contact points as the torso leans. Crossed
      // hands already have their own fitted targets in restOnThigh.
      const reference = this.loops[1].Resting[0].pose;
      const before = lap.support < 1 ? p.slice() : undefined;
      this.bend(
        p,
        "upper_arm" + side,
        "forearm" + side,
        "hand" + side,
        "elbow" + side,
        this.at(reference, "hand" + side),
        [s * 0.63, 1, -0.65],
        0.002,
      );
      rotate(p, hand, product(transform(reference, hand.index), conj(transform(p, hand.index))));
      if (before) p.set(this.blend(before, p, lap.support, upper.chain));
    }
    if (lap.side !== s) return;
    if (lap.taps) {
      for (const [k, digit] of ["Index", "Middle", "Ring", "Little"].entries()) {
        turn(p, j[digit + "1" + side], -17 * lap.taps[k], 0, 0);
        turn(p, j[digit + "2" + side], 6 * lap.taps[k], 0, 0);
      }
    }
    const lift = lap.inspect || lap.prop;
    if (lift) {
      const before = p.slice();
      if (lap.inspect) {
        const twist = lap.rotate;
        this.reachFor(
          p,
          side,
          s,
          [s * (0.153 - 0.027 * twist), -0.317, 1.382 + 0.02 * twist],
          [-s * (0.43 - 0.28 * twist), -0.19, 1],
          [s * (0.29 - 1.35 * twist), -1, 0.1],
          1,
          "speech",
        );
      } else {
        const head = transform(p, j.head.index);
        const dir = (v: number[]) => product(product(head, [...v, 0]), conj(head)).slice(0, 3);
        this.reachFor(
          p,
          side,
          s,
          position(head, [s * 0.075, -0.112, 1.539]),
          dir([-s * 0.22, 0.05, 1]),
          dir([-s, 0.65, 0]),
          1,
          "fist",
        );
      }
      p.set(this.blend(before, p, lift, upper.chain));
      turn(p, upper, -6 * Math.sin(Math.PI * lift), -s * 4 * Math.sin(Math.PI * lift), 0);
    }
    if (lap.extend || lap.bounce) {
      if (f.current === "sit") {
        const swing = 15 * lap.extend + 3.2 * lap.bounce;
        turn(p, j["shin" + side], -swing, 0, 0);
        turn(p, j["knee" + side], -0.5 * swing, 0, 0);
        turn(p, j["foot" + side], 10 * lap.extend - 4 * lap.bounce, 0, 0);
      } else {
        // Keep both crossed shins supported. Only the free end of the foot moves.
        turn(p, j["foot" + side], -2 * lap.extend, s * (7 * lap.extend + 5 * lap.bounce), 0);
        turn(p, j["toes" + side], 0, s * (5 * lap.extend + 4 * lap.bounce), 0);
      }
    }
  }

  private counterbalance(p: Float32Array, [x, y]: number[]) {
    if (Math.abs(x) + Math.abs(y) < 1e-5) return;
    const j = this.rig.joints;
    const old = p.slice();
    // In metres. Shift opposite the lean, lifting the loaded hip slightly.
    // Lower the pelvis enough for the longer reach on the supporting side.
    turn(p, j.hips, 0, 0.65 * x, -1.7 * x, [
      -0.022 * x,
      -0.013 * y,
      -0.0016 * Math.abs(x) - 0.002 * y * y,
    ]);
    for (const side of [".L", ".R"]) {
      const thigh = "thigh" + side,
        shin = "shin" + side,
        foot = "foot" + side;
      const hip = this.at(old, thigh),
        ankle = this.at(old, foot);
      const axis = unit(subtract(ankle, hip)),
        knee = subtract(this.at(old, shin), hip);
      // Preserve the clip's bend direction even as the legs start to fold.
      const pole = knee.map((v, i) => v - axis[i] * dot(knee, axis));
      this.bend(p, thigh, shin, foot, "knee" + side, ankle, pole, 0);
      // Preserve both sole orientation and toe articulation from the base clip.
      for (const i of j[foot].chain) p.set(transform(old, i), 8 * i);
    }
  }

  // Wrist path in pelvis space. Carry the elbow out and back first so the
  // fingertips clear the pocket as the hand settles onto the waist.
  private restArm(p: Float32Array, f: Frame, side: string, sign: number) {
    const j = this.rig.joints;
    const hip = transform(p, j.hips.index);
    const upper = "upper_arm" + side,
      fore = "forearm" + side,
      hand = "hand" + side;
    const weight = Math.max(0, sign * f.handOnHip);
    const arc = Math.sin(Math.PI * weight);
    const phase = f.armTime * (sign > 0 ? 1.08 : 0.93) + sign * 1.7;
    const soft = f.outfit !== "day";
    const wrist = position(hip, [
      sign * ((soft ? 0.246 : 0.213) + 0.005 * Math.sin(phase)),
      -0.049 + 0.012 * Math.sin(phase * 0.82),
      1.045,
    ]);
    const shoulder = this.at(p, upper);
    // Keep a small amount of flex even when the shoulders shift with gaze.
    const axis = unit(subtract(wrist, shoulder));
    const drop = shoulder.map((v, i) => v + axis[i] * (0.463 + 0.001 * Math.sin(phase)));
    const contact = position(hip, [sign * (soft ? 0.178 : 0.17), -0.056, 1.164]);
    const target = mix(drop, contact, weight);
    target[0] += sign * 0.055 * arc;
    target[1] -= 0.047 * arc;
    const pole = [sign * (0.32 + 0.68 * weight), 0.95 - 0.26 * weight, 0];
    const old = f.standing < 1 ? p.slice() : null;
    this.bend(p, upper, fore, hand, "elbow" + side, target, pole, 0.002);

    const center = this.at(p, hand);
    const direction = mix([sign * 0.042, -0.13, -1], [-sign * 0.43, -0.72, -0.62], weight);
    this.aim(
      p,
      hand,
      "Middle1" + side,
      center.map((x, i) => x + direction[i]),
    );
    // Curl from the index toward the little finger around the knuckle line.
    const across = unit(subtract(this.at(p, "Little1" + side), this.at(p, "Index1" + side)));
    const normal = unit(cross(across, direction));
    const thumb = -(1 - weight) * 0.075;
    rotate(p, j["Thumb1" + side], [...normal.map((x) => x * Math.sin(thumb)), Math.cos(thumb)]);
    for (const [i, finger] of ["Index", "Middle", "Ring", "Little"].entries()) {
      const gather = (i - 1.5) * 0.043 * (1 - 0.5 * weight);
      rotate(p, j[finger + "1" + side], [
        ...normal.map((x) => x * Math.sin(gather)),
        Math.cos(gather),
      ]);
      const a =
        (sign * (6 + 2.6 * i + 1.6 * Math.sin(phase + i * 0.4)) * (1 - 0.58 * weight) * Math.PI) /
        360;
      for (const segment of [1, 2, 3]) {
        const theta = a * (segment === 1 ? 0.7 : segment === 2 ? 1 : 0.55);
        rotate(p, j[finger + segment + side], [
          ...across.map((x) => x * Math.sin(theta)),
          Math.cos(theta),
        ]);
      }
    }
    if (old) p.set(this.blend(old, p, f.standing, j[upper].chain));
  }

  // Pivot both shoes around the front of the soles. Carry the entire
  // skeleton through the ankle's arc so the legs retain their lengths.
  private liftHeels(p: Float32Array, amount: number, pajamas: boolean) {
    const j = this.rig.joints;
    const degrees = 10.5 * amount;
    const a = (degrees * Math.PI) / 180;
    const reach = pajamas ? 0.201 : 0.193;
    const height = pajamas ? 0.092 : 0.097;
    turn(p, j.hips, 0, 0, 0, [
      0,
      reach * (Math.cos(a) - 1) - height * Math.sin(a),
      reach * Math.sin(a) + height * (Math.cos(a) - 1),
    ]);
    for (const side of [".L", ".R"]) turn(p, j["foot" + side], degrees, 0, 0);
  }

  private standingIdle(p: Float32Array, f: Frame, side: string, s: number) {
    const idle = f.moment.upright!;
    const lead = s === idle.side;
    // Release a reach on its own curve, even as the legs begin to sit.
    const lift = lead ? idle.touch || idle.reach || idle.offer : idle.cover;
    if (!lift) return;
    const j = this.rig.joints,
      upper = j["upper_arm" + side];
    const before = p.slice();
    const base = transform(
      p,
      idle.touch ? j.head.index : idle.offer ? j.hips.index : j.chest.index,
    );
    const dir = (v: number[]) => product(product(base, [...v, 0]), conj(base)).slice(0, 3);
    let wrist: number[], fingers: number[], palm: number[];
    let pole = [s * 0.54, 0.52, -0.65];
    let grip: Grip = "speech";
    if (idle.touch) {
      const t = idle.stroke;
      // Follow the strand from the temple out past the curve below the jaw.
      wrist = [
        s * (0.143 + 0.015 * Math.sin(Math.PI * t) - 0.01 * t),
        -0.119 - 0.062 * ease((t - 0.31) / 0.69),
        1.588 - 0.132 * t,
      ];
      fingers = [-s * 0.34, 0.43, 1];
      palm = [-s, 0.4, -0.1];
      pole = [s * 0.78, -0.35, -1];
    } else if (idle.reach) {
      const sleeve = f.outfit === "day" ? 0.139 : 0.146;
      wrist = [
        -s * (0.045 + 0.016 * idle.knead),
        -sleeve + 0.007 * idle.knead,
        1.455 - 0.022 * idle.knead,
      ];
      fingers = [-s, 0.6, 0.32 - 0.21 * idle.knead];
      palm = [s * 0.36, 1, -0.28];
      pole = [s * 0.42, -1, -0.54];
    } else if (lead) {
      wrist = [s * 0.032, -0.164, 1.115];
      fingers = [-s * 0.68, 0.06, -1];
      palm = [s * 0.19, 1, 0];
    } else {
      wrist = [s * 0.037, -0.213, 1.145];
      fingers = [-s, 0.27, -0.42];
      palm = [s * 0.27, 1, 0.08];
      grip = "cup";
    }
    this.bend(
      p,
      "upper_arm" + side,
      "forearm" + side,
      "hand" + side,
      "elbow" + side,
      position(base, wrist),
      dir(pole),
      0.002,
    );
    this.shapeHand(p, side, s, dir(fingers), dir(palm), grip);
    p.set(this.blend(before, p, lift, upper.chain));
    const arc = Math.sin(Math.PI * lift);
    turn(
      p,
      upper,
      (idle.touch ? 6 : idle.reach ? -10 : -12) * arc,
      -s * (idle.touch ? 7 : 4) * arc,
      0,
    );
  }

  private stretchArm(p: Float32Array, side: string, sign: number, weight: number) {
    const j = this.rig.joints,
      upper = "upper_arm" + side,
      hand = "hand" + side;
    const before = p.slice();
    const chest = transform(p, j.chest.index);
    const arc = Math.sin(Math.PI * weight);
    // Circle out around the hair. The elbow travels wider than the wrist
    // and only straightens during the last part of the reach.
    const wrist = mix(this.at(p, hand), position(chest, [sign * 0.32, -0.137, 1.844]), weight);
    wrist[0] += sign * 0.066 * arc;
    wrist[1] -= 0.195 * arc;
    this.bend(p, upper, "forearm" + side, hand, "elbow" + side, wrist, [sign, 0.62, -0.84], 0.005);
    const bent = p.slice();
    const forward = unit(subtract(this.at(p, hand), this.at(p, "forearm" + side)));
    const direction = mix(forward, [-sign * 0.42, -0.45, 1], ease((weight - 0.48) / 0.52));
    this.shapeHand(p, side, sign, direction, [-sign * 0.53, -1, 0.1], "fist");
    p.set(this.blend(bent, p, ease(weight / 0.4), j[hand].chain));
    p.set(this.blend(before, p, ease(weight / 0.28), j[upper].chain));
  }

  private support(p: Float32Array, weight: number) {
    const j = this.rig.joints;
    const target = position(transform(p, j.head.index), [-0.031, -0.108, 1.576]);
    const old = p.slice();
    this.bend(
      p,
      "upper_arm.R",
      "forearm.R",
      "hand.R",
      "elbow.R",
      target,
      [-0.18, -0.34, -0.6],
      0.002,
    );
    this.aim(
      p,
      "hand.R",
      "Middle1.R",
      position(transform(p, j.head.index), [0.034, -0.108, 1.602]),
    );
    p.set(this.blend(old, p, weight, j["upper_arm.R"].chain));
  }

  // Orient the palm from the wrist-to-knuckle line and a perpendicular
  // palm normal. The second constraint prevents a mirrored or twisting grip.
  private shapeHand(
    p: Float32Array,
    side: string,
    sign: number,
    direction: number[],
    palm: number[],
    grip: Grip,
    thumb?: number[],
  ) {
    const j = this.rig.joints,
      hand = "hand" + side;
    const axis = unit(direction);
    const wrist = this.at(p, hand);
    this.aim(
      p,
      hand,
      "Middle1" + side,
      wrist.map((x, i) => x + axis[i]),
    );
    const across = () => unit(subtract(this.at(p, "Little1" + side), this.at(p, "Index1" + side)));
    const from = unit(cross(across(), axis)).map((v) => v * sign);
    const to = unit(
      subtract(
        palm,
        axis.map((v) => v * dot(palm, axis)),
      ),
    );
    const swivel = Math.atan2(dot(axis, cross(from, to)), dot(from, to)) / 2;
    rotate(p, j[hand], [...axis.map((v) => v * Math.sin(swivel)), Math.cos(swivel)]);
    // Start from the bind fingers so the seated and standing idle curls
    // cannot accumulate under a prop grip.
    for (const i of j[hand].chain) p.set(transform(p, j[hand].index), 8 * i);
    const bendAxis = across();
    const curl = (name: string, vec: number[], degrees: number) => {
      const t = (sign * degrees * Math.PI) / 360;
      rotate(p, j[name + side], [...vec.map((v) => v * Math.sin(t)), Math.cos(t)]);
    };
    const closed =
      grip === "fist" ||
      grip === "point" ||
      grip === "cheer" ||
      grip === "peace" ||
      grip === "promise" ||
      grip === "ponder";
    // The knuckles form a sloping arc. Flex perpendicular to the palm's
    // length, not around the diagonal between the first and last knuckle.
    const hinge = unit(cross(axis, to)).map((v) => v * sign);
    for (const [k, finger] of ["Index", "Middle", "Ring", "Little"].entries()) {
      if (closed || grip === "palm") {
        const first = this.at(p, finger + "1" + side);
        const segment = subtract(this.at(p, finger + "2" + side), first);
        const spread = (Math.atan2(dot(segment, hinge), dot(segment, axis)) * 180) / Math.PI;
        // Unfold just the selected fingers, keeping the others in the shared grip.
        const vSign = grip === "peace" && k < 2;
        const little = grip === "promise" && k === 3;
        const fan = vSign ? (k === 0 ? 14 : -11) : little ? -15 : (k - 1.5) * 1.6;
        curl(finger + "1", to, spread + fan);
        if ((grip === "point" && k === 0) || vSign || little || grip === "palm") {
          curl(finger + "2", hinge, little ? 3 : -5);
          continue;
        }
        if (grip === "ponder") {
          curl(finger + "1", hinge, k ? 41 + 5 * k : 3);
          curl(finger + "2", hinge, k ? 56 + 3 * k : 6);
          curl(finger + "3", hinge, k ? 25 : 0);
          continue;
        }
        // The bind fingers already flex slightly toward the tips.
        curl(finger + "1", hinge, 81);
        curl(finger + "2", hinge, 91 - k);
        curl(finger + "3", hinge, 40 + k);
        continue;
      }
      curl(finger + "1", to, (k - 1.5) * 4);
      const angles =
        grip === "speech"
          ? [3 + 3 * k, 6 + 4 * k, 3 + 2 * k]
          : grip === "cup"
            ? [15, 25, 18]
            : grip === "smile"
              ? [3 + k * 3, 9 + k * 2, 4]
              : [5, 0, -2];
      angles.forEach((a, i) => curl(finger + (i + 1), bendAxis, a));
    }
    if (grip === "speech" || grip === "palm") {
      curl("Thumb2", bendAxis, 9);
      return;
    }
    if (thumb) {
      this.aim(p, "Thumb1" + side, "Thumb2" + side, thumb);
      this.aim(p, "Thumb2" + side, "Thumb3" + side, thumb);
      return;
    }
    if (closed) {
      // Rest the thumb across the curled fingers, outside the palm.
      const base = this.at(p, "Thumb1" + side);
      const thumbTarget = (along: number, out: number, up: number) =>
        base.map((v, i) => v + along * hinge[i] + out * to[i] + up * axis[i]);
      if (grip === "peace") {
        // With two fingers raised the thumb reaches across to the ring finger.
        this.aim(p, "Thumb1" + side, "Thumb2" + side, thumbTarget(0.012, 0.019, 0.01));
        this.aim(p, "Thumb2" + side, "Thumb3" + side, thumbTarget(0.038, 0.055, 0.022));
        curl("Thumb3", axis, 30);
        return;
      }
      this.aim(p, "Thumb1" + side, "Thumb2" + side, thumbTarget(0.003, 0.018, 0.006));
      this.aim(p, "Thumb2" + side, "Thumb3" + side, thumbTarget(0.012, 0.041, 0.015));
      curl("Thumb3", axis, 38);
      return;
    }
    const tip = this.at(p, "Index3" + side);
    this.aim(p, "Thumb1" + side, "Thumb2" + side, [tip[0] - sign * 0.014, tip[1], tip[2] - 0.012]);
    const middle = this.at(p, "Ring3" + side);
    this.aim(p, "Thumb2" + side, "Thumb3" + side, [
      middle[0],
      middle[1] - 0.011,
      middle[2] - 0.012,
    ]);
    curl("Thumb3", bendAxis, 4);
  }

  private reachFor(
    p: Float32Array,
    side: string,
    sign: number,
    target: number[],
    direction: number[],
    normal: number[],
    weight: number,
    grip: Grip,
    thumb?: number[],
  ) {
    const j = this.rig.joints,
      upper = "upper_arm" + side,
      fore = "forearm" + side,
      hand = "hand" + side;
    const fist = grip === "fist" || grip === "smile";
    const old = p.slice();
    const arc = Math.sin(Math.PI * weight);
    const wrist = mix(this.at(p, hand), target, weight);
    wrist[0] += sign * arc * (fist ? 0.085 : 0.045);
    wrist[1] -= arc * (fist ? 0.18 : 0.105);
    this.bend(
      p,
      upper,
      fore,
      hand,
      "elbow" + side,
      wrist,
      [sign * (fist ? 1 - 0.54 * weight : 0.52), fist ? -0.68 * weight : 0.32, -1],
      0.002,
    );
    const lifted = weight < 0.85 ? p.slice() : undefined;
    this.shapeHand(p, side, sign, direction, normal, grip, thumb);
    // Keep the old wrist articulation through the beginning of the lift.
    if (lifted) p.set(this.blend(lifted, p, ease(weight / 0.85), j[hand].chain));
    if (weight < 0.3) p.set(this.blend(old, p, ease(weight / 0.3), j[upper].chain));
  }

  private gestureHand(
    p: Float32Array,
    side: string,
    s: number,
    weight: number,
    kind: NonNullable<Frame["gesture"]>["kind"] | HandAccent,
    strength: number,
    accent: number,
  ) {
    let grip: Grip = "speech";
    const chest = transform(p, this.rig.joints.chest.index);
    const dir = (v: number[]) => product(product(chest, [...v, 0]), conj(chest)).slice(0, 3);
    const beat = strength * accent;
    // Targets are relative to the animated chest, including when seated.
    let wrist = [
      s * (0.193 + 0.036 * beat),
      -0.293 - 0.047 * beat,
      1.24 + 0.072 * strength + 0.046 * beat,
    ];
    let axis = [-s * 0.17, -1, 0.35 + 0.48 * beat];
    let palm = [-s, 0, 0.28];
    if (kind === "point") {
      wrist = [s * 0.209, -0.243, 1.486 + 0.042 * beat];
      axis = [-s * 0.04, -0.12, 1];
      palm = [-s, 0.47, 0];
      grip = "point";
    } else if (kind === "shrug") {
      wrist = [s * 0.312, -0.197, 1.429 + s * 0.019];
      axis = [s * 0.82, -0.62, 0.21];
      palm = [-s * 0.23, -0.19, 1];
    } else if (kind === "cheer") {
      wrist = [s * 0.15, -0.216, 1.341 + 0.088 * beat + (s === 1 ? 0.018 : 0)];
      axis = [-s * 0.21, -0.19, 1];
      palm = [-s, 0.58, 0];
      grip = "cheer";
    } else if (kind === "peace") {
      wrist = [s * 0.175, -0.212, 1.51 + 0.034 * beat];
      axis = [-s * (0.18 + 0.13 * beat), -0.1, 1];
      palm = [-s * 0.23, -1, 0];
      grip = "peace";
    } else if (kind === "promise") {
      wrist = [s * (0.161 - 0.049 * beat), -0.263 - 0.113 * beat, 1.383 + 0.077 * beat];
      axis = [-s * 0.2, -0.45, 1];
      palm = [-s * 1.06, 1, 0];
      grip = "promise";
    } else if (kind === "decline") {
      wrist = [s * (0.194 + 0.018 * beat), -0.26, 1.383];
      axis = [s * (0.12 + 0.16 * beat), -0.25, 1];
      palm = [-s * 0.17, -1, 0];
      grip = "palm";
    } else if (kind === "unfold") {
      // A low, outward roll of the palm for a secondary point.
      wrist = [s * (0.214 + 0.078 * beat), -0.268 - 0.039 * beat, 1.17 + 0.048 * beat];
      axis = [s * (0.31 * beat - 0.12), -1, 0.06 + 0.18 * beat];
      palm = [-s * (0.86 - 0.65 * beat), 0, 0.82];
    } else if (kind === "offer") {
      wrist = [
        s * (0.244 + 0.04 * beat),
        -0.322 - 0.04 * strength,
        1.277 + 0.072 * strength + 0.032 * beat,
      ];
      axis = [s * 0.31, -1, 0.23 + 0.22 * beat];
      palm = [-s * 0.28, 0, 1];
    } else if (kind === "weigh") {
      wrist = [s * (0.25 + 0.026 * beat), -0.29, 1.285 + 0.047 * strength + 0.018 * beat];
      axis = [s * 0.64, -1, 0.2];
      palm = [-s * 0.18, 0, 1];
    } else if (kind === "heart") {
      wrist = [s * 0.111, -0.181, 1.353 + 0.009 * beat];
      axis = [-s * 0.85, 0.1, 0.78];
      palm = [0, 1, 0];
    } else if (kind === "open") {
      wrist = [
        s * (0.255 + 0.055 * strength + 0.041 * beat),
        -0.262,
        1.302 + 0.122 * strength + 0.039 * beat,
      ];
      axis = [s * 0.39, -0.71, 0.83 + 0.31 * beat];
      palm = [-s, -0.47, 0.35];
    } else if (kind === "soothe") {
      wrist = [s * 0.174, -0.302 - 0.04 * strength, 1.31 + 0.032 * beat];
      axis = [-s * 0.35, -1, 0.08 + 0.18 * beat];
      palm = [-s * 0.17, -0.22, -1];
    }
    // Solve the endpoint, then interpolate the joints once. Layering a
    // second wrist ease over a moving IK target snaps fingers on release.
    const rest = p.slice();
    const upper = this.rig.joints["upper_arm" + side];
    this.reachFor(p, side, s, position(chest, wrist), dir(axis), dir(palm), 1, grip);
    p.set(this.blend(rest, p, weight, upper.chain));
    const arc = Math.sin(Math.PI * weight);
    turn(p, upper, -5 * arc, -s * 6 * arc, 0);
  }

  private cradledCup(p: Float32Array, f: Frame) {
    const { cup, sip, tip } = f.interaction;
    const j = this.rig.joints;
    const chest = transform(p, j.chest.index),
      head = transform(p, j.head.index);
    const angle = -sipAngle * tip;
    const q = [Math.sin(angle / 2), 0, 0, Math.cos(angle / 2)];
    // Pivot around the back of the rim, so the cup stays against the lips
    // through the tilt. Keep it upright in world space before contact.
    const lips = position(head, [0, -0.108, 1.626]);
    const contact = subtract(lips, position([...q, 0, 0, 0, 0], rim));
    // Close the hands first. Lift the cup from waist height once both palms meet it.
    const lift = ease((cup - 0.63) / 0.37);
    const hold = position(chest, [
      0,
      -0.315 + 0.01 * lift,
      1.198 + 0.176 * lift + 0.003 * Math.sin(f.armTime * 1.4),
    ]);
    const center = mix(hold, contact, sip);
    center[1] -= 0.024 * Math.sin(sip * Math.PI);
    const vessel = [...q, ...product([...center, 0], q).map((x) => x / 2)];
    for (const s of [-1, 1]) {
      const wrist = position(vessel, [s * 0.088, 0.046, -0.034]);
      const dir = (v: number[]) => product(product(q, [...v, 0]), conj(q)).slice(0, 3);
      this.reachFor(
        p,
        s === 1 ? ".L" : ".R",
        s,
        wrist,
        dir([-s * 0.21, -1, 0.27]),
        dir([-s, 0, 0]),
        Math.min(1, cup / 0.8),
        "cup",
        position(vessel, [s * 0.049, 0.043, 0.028]),
      );
    }
    return vessel;
  }

  private ponder(p: Float32Array, weight: number, tap: number) {
    // Solve the fingertip pose relative to the moving jaw, then ease the
    // whole arm into it. A small lift and return reads as one light tap.
    const head = transform(p, this.rig.joints.head.index);
    const dir = (v: number[]) => product(product(head, [...v, 0]), conj(head)).slice(0, 3);
    const before = p.slice();
    this.reachFor(
      p,
      ".R",
      -1,
      position(head, [-0.067, -0.135 - 0.012 * tap, 1.486 - 0.009 * tap]),
      dir([0.38, 0.24, 1]),
      dir([0.86, 1, 0]),
      1,
      "ponder",
    );
    const upper = this.rig.joints["upper_arm.R"];
    p.set(this.blend(before, p, weight, upper.chain));
    turn(p, upper, -9 * Math.sin(Math.PI * weight), 5 * Math.sin(Math.PI * weight), 0);
  }

  private hideSmile(p: Float32Array, f: Frame) {
    const head = transform(p, this.rig.joints.head.index);
    const dir = (v: number[]) => product(product(head, [...v, 0]), conj(head)).slice(0, 3);
    const wrist = position(head, [-0.078, -0.148, 1.546 + 0.003 * f.interaction.laugh]);
    this.reachFor(
      p,
      ".R",
      -1,
      wrist,
      dir([0.76, 0.04, 0.69]),
      dir([0, 1, 0]),
      f.interaction.giggle,
      "smile",
      position(head, [-0.022, -0.12, 1.56]),
    );
  }

  private activities(p: Float32Array, f: Frame) {
    const j = this.rig.joints,
      head = transform(p, j.head.index),
      chest = transform(p, j.chest.index);
    const localDir = (base: Vec, v: number[]) =>
      product(product(base, [...v, 0]), conj(base)).slice(0, 3);
    const lift = f.book,
      pitch = 0.39 + 0.4 * lift + 0.014 * Math.sin(f.armTime * 1.3);
    const q = [Math.sin(pitch / 2), 0, 0, Math.cos(pitch / 2)];
    const center = [
      0.004 * Math.sin(f.armTime * 0.92),
      -0.293 - 0.031 * lift,
      1.185 + 0.168 * lift + 0.004 * Math.sin(f.armTime * 1.62),
    ];
    const book = compose(chest, [...q, ...product([...center, 0], q).map((v) => v / 2)]);
    for (const [k, side] of [".L", ".R"].entries()) {
      const sign = k === 0 ? 1 : -1;
      if (lift > 0) {
        this.reachFor(
          p,
          side,
          sign,
          position(book, [sign * (coverWidth + 0.052), coverRise - 0.004, -0.115]),
          localDir(book, [-sign * 0.76, -0.31, 0.67]),
          localDir(book, [-sign * 0.4, 1, 0]),
          lift,
          "book",
          position(book, [sign * 0.144, 0.08, -0.057]),
        );
      }
      const w = f.rub[k];
      if (w > 0) {
        const phase = (f.rubTime - 1) * Math.PI * 3.1 + k * 0.8;
        const contact = ease((w - 0.82) / 0.18);
        const point = [
          sign * (0.077 + 0.007 * contact * Math.cos(phase)),
          -0.111 - 0.002 * Math.sin(phase),
          1.619 + 0.007 * contact * Math.sin(phase),
        ];
        this.reachFor(
          p,
          side,
          sign,
          position(head, point),
          localDir(head, [-sign * 0.49, 0.21, 0.85]),
          localDir(head, [0, -1, 0.18]),
          w,
          "fist",
        );
      }
    }
    return book;
  }

  evaluate(f: Frame) {
    const data = this.rig,
      j = data.joints;
    const seat = seats.indexOf(f.current);
    const idle = (k: number) => this.loops[k][f.idle][f.idleFrame];
    let p = idle(seat).pose.slice();
    let offset = seat ? [0, 0, 0] : [0, -0.4594, 0.3618];
    let fit = [+(seat === 1), +(seat === 2)];
    const r = f.route;
    if (r) {
      const clip = this.routes[r.index],
        i = Math.floor(r.frame),
        t = r.frame - i;
      const a = clip[i],
        b = clip[i + 1];
      offset = mix(a.offset, b.offset, t);
      fit = mix(a.fit, b.fit, t);
      p = this.blend(a.pose, b.pose, t);
      const entry = ease(1 - r.frame / 10),
        exit = ease(1 - (r.length - r.frame) / 12);
      if (entry) p = this.blend(p, idle(seat).pose, entry);
      if (exit) p = this.blend(p, idle(seat + (r.index < 2 ? 1 : -1)).pose, exit);
    }
    const facialIdle = this.loops[seat][f.idle][f.faceFrame].face;
    const face = Object.fromEntries(data.keys.map((name, i) => [name, facialIdle[i] ?? 0]));
    Object.assign(face, f.face);
    // Smile and brow height can come from the idle loop or a reaction.
    if (f.facial) {
      face.Smile = face.Smile * (1 - f.facial.weight) + f.facial.Smile;
      face["Brow lift"] *= 1 - f.facial.weight;
    }
    face["Look X"] = f.eyes[0];
    face["Look Y"] = f.eyes[1];
    let correctiveOrigin = transform(p, j.chest.index).slice();
    // Fold the outer shin in toward the opposite ankle as the legs cross.
    // The exported knee helper bisects the shin rotation.
    if (fit[1]) {
      const tuck = ease(fit[1]);
      turn(p, j["shin.L"], 0, 0, -4 * tuck);
      turn(p, j["knee.L"], 0, 0, -2 * tuck);
      turn(p, j["foot.L"], 0, 4 * tuck, -24 * tuck);
      turn(p, j["shin.R"], 0, -2 * tuck, 1.5 * tuck);
      turn(p, j["knee.R"], 0, -tuck, 0.75 * tuck);
      turn(p, j["foot.R"], 0, 0, 8 * tuck);
    }
    this.counterbalance(p, f.balance);
    const upright = f.moment.upright;
    if (upright?.rise && f.standing)
      this.liftHeels(p, upright.rise * f.standing, f.outfit !== "day");
    turn(p, j.spine, f.spine[0], f.spine[1], f.spine[2]);
    turn(p, j.chest, f.body[0], f.body[1], f.body[2]);
    turn(p, j.head, f.head[0], f.head[1], f.head[2]);
    turn(p, j.ponytail, ...f.hair.pony);
    turn(p, j.fringe, ...f.hair.fringe);
    for (const [side, s] of [
      [".L", 1],
      [".R", -1],
    ] as const) {
      const k = s === 1 ? 0 : 1;
      turn(p, j["lock" + side], ...f.hair.locks[k].root);
      turn(p, j["lock.tip" + side], ...f.hair.locks[k].end);
      if (upright?.strand && s === upright.side) {
        turn(p, j["lock" + side], 3 * upright.strand, -s * 9 * upright.strand, 0);
        turn(p, j["lock.tip" + side], -5 * upright.strand, -s * 7 * upright.strand, 0);
      }
      const cheek = f.moment.lap;
      if (cheek?.prop && cheek.side === s) {
        // The wrist nudges the loose strand out along the cheek.
        turn(p, j["lock" + side], 2 * cheek.prop, -s * 6 * cheek.prop, 0);
        turn(p, j["lock.tip" + side], 4 * cheek.prop, -s * 5 * cheek.prop, 0);
      }
      const { bend, tip, swivel } = f.ears[k];
      turn(p, j["ear" + side], -0.5 * swivel, s * bend * 0.51, -s * swivel * 0.5);
      turn(p, j["ear.lower" + side], 0, s * bend * 0.21, 0);
      turn(p, j["ear.upper" + side], 0, s * tip * 0.18, 0);
      turn(p, j["ear.tip" + side], 0, s * tip * 0.1, 0);
      const shoulder =
        f.moment.shoulder +
        f.turn.shoulder +
        s * 5 * f.moment.shrug +
        14 * f.stretch[k] +
        4 * f.interaction.laugh +
        (f.facial?.shrug ?? 0) * f.handAccent * (8 + s * 1.5);
      if (shoulder) turn(p, j["clavicle" + side], 0, -s * shoulder, 0);
      if (f.standing > 0) this.restArm(p, f, side, s);
      if (upright) this.standingIdle(p, f, side, s);
      const joy = !r && !f.wave && !f.chin ? f.joy : 0;
      if (joy) turn(p, j["upper_arm" + side], -7 * joy, -s * 6 * joy, 0);
      const lap = ease((fit[1] - 0.86) / 0.14);
      if (lap) this.restOnThigh(p, side, s, lap, f.outfit !== "day");
      if (f.moment.lap) this.seatedIdle(p, f, side, s);
      if (f.gesture?.lift[k]) {
        const { kind, strength, accent, lift } = f.gesture;
        this.gestureHand(p, side, s, lift[k], kind, strength, accent);
      }
      if (f.handAccent && f.facial) {
        for (const kind of handAccents) {
          const arm = handCues[kind].side;
          if (arm && arm !== s) continue;
          const weight = f.handAccent * f.facial[kind];
          if (weight > 0.0001) this.gestureHand(p, side, s, weight, kind, 1, f.facial.beat);
        }
      }
      if (f.stretch[k]) this.stretchArm(p, side, s, f.stretch[k]);
    }
    f.tail.forEach(([x, y, z], i) => turn(p, j["tail." + i], x, y, z));
    if (f.fold > 0.001) {
      const target = p.slice();
      const arms = [".L", ".R"].flatMap((side) => j["upper_arm" + side].chain);
      for (const i of arms)
        target.set(compose(transform(p, j.chest.index), transform(this.folded, i)), 8 * i);
      p = this.blend(p, target, f.fold, arms);
    }
    if (f.wave) {
      const i = Math.floor(f.wave),
        weight = f.waveBlend;
      const target = this.blend(this.wave[i], this.wave[Math.min(120, i + 1)], f.wave - i);
      // The cached elbow vertices live in the exported wave frame, not
      // the idle pose. Attach them to exactly the same torso as the arm.
      correctiveOrigin = transform(this.wave[Math.round(f.wave)], j.chest.index).slice();
      p = this.blend(p, target, weight, j["clavicle.R"].chain);
    }
    if (f.turn.ponder > 0.001) this.ponder(p, f.turn.ponder, f.turn.tap);
    if (f.chin > 0.002) this.support(p, f.chin);
    if (f.interaction.giggle) this.hideSmile(p, f);
    const prop = f.interaction.cup
      ? this.cradledCup(p, f)
      : f.book || f.rub.some((w) => w > 0)
        ? this.activities(p, f)
        : undefined;
    // Extra skinning transforms after the export: wave corrective,
    // ponytail tip, chin and the active prop.
    const palette = new Float32Array(p.length + 32);
    palette.set(p);
    setJaw(data, palette, j.jaw.index, face.Speak);
    setJaw(data, palette, data.bones.length + 2, face.Chin);
    palette.set(relative(transform(p, j.chest.index), correctiveOrigin), p.length);
    if (prop) palette.set(prop, p.length + 24);
    const tip = data.bones.length + 1;
    palette.set(transform(p, j.ponytail.index), tip * 8);
    turn(palette, { index: tip, chain: [tip], pivot: [0.147, 0.032, 1.686] }, ...f.hair.tip);
    return { palette, offset, fit, face };
  }
}
