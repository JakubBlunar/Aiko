import { ease } from "./catalogue";
import { position, inverse, skinTransform, type Rig } from "./mixer";

// The two packed correctives are sparse, six floats per vertex (position, normal).
type Hem = { left: boolean; first: number; raised: Float32Array };
export type Fit = [number[], Float32Array, Float32Array, Hem?];
type Point = number[];
type Warp = (x: number, y: number, z: number) => Point;

// Carry the normal along the warped surface, including the thin edge of the hem.
function warpVertex(base: Float32Array, i: number, warp: Warp) {
  const x = base[i],
    y = base[i + 1],
    z = base[i + 2];
  const nx = base[i + 3],
    ny = base[i + 4],
    nz = base[i + 5];
  const p = warp(x, y, z);
  const tangent = (a: number, b: number, c: number) =>
    warp(x + 0.0001 * a, y + 0.0001 * b, z + 0.0001 * c).map((v, k) => v - p[k]);
  const [a, b, c] = Math.abs(nz) > 0.94 ? [nz, 0, -nx] : [-ny, nx, 0];
  const [u, v, w] = tangent(a, b, c);
  const [s, t, r] = tangent(ny * c - nz * b, nz * a - nx * c, nx * b - ny * a);
  const normal = [v * r - w * t, w * s - u * r, u * t - v * s];
  const length = Math.hypot(...normal);
  return [...p, ...normal.map((n, k) => (length > 1e-14 ? n / length : base[i + 3 + k]))];
}

// The illustrated seat and two leg panels are closed shells. Following the
// continuous garment's nearest vertices pulled each inner cap across the
// opposite thigh. Give the seat to the pelvis and each cap to its own thigh.
// Convert back to bind space once so the normal seated transition still works.
function trousers(name: string, base: Float32Array, fit: Fit, rig: Rig, pose: Float32Array) {
  const seat = name === "Joggers / seat";
  const joint = rig.joints[seat ? "hips" : "thigh" + name.slice(-2)];
  const bone = pose.subarray(joint.index * 8, joint.index * 8 + 8);
  const target: Warp = seat
    ? (x, y, z) =>
        position(bone, [
          0.97 * x,
          y * (0.77 + 0.21 * ease(-y / 0.075)) - 0.004,
          1.091 + (z - 1.09) * 0.8 + 0.027 * ease((y + 0.015) / 0.09) * ease((1.085 - z) / 0.08),
        ])
    : (x, y, z) => {
        const p = position(bone, [x, y, z]);
        p[2] += 0.032 * ease((1.08 - p[2]) / 0.145);
        return p;
      };
  const [ids, , crossed] = fit;
  ids.forEach((id, index) => {
    const i = id * 17,
      z = base[i + 2];
    const weight = seat ? ease((1.123 - z) / 0.053) : ease((z - 0.81) / 0.1);
    if (!weight) return;
    const back = inverse(skinTransform(pose, base, i));
    const fitted = warpVertex(base, i, (x, y, z) => position(back, target(x, y, z)));
    for (let k = 0; k < 6; k++) {
      const offset = index * 6 + k;
      crossed[offset] += weight * (fitted[k] - base[i + k] - crossed[offset]);
    }
  });
}

// Bend both layers of the jacket around the raised thighs. The pocket tabs,
// zips and studs must travel on the same arc to stay on top of the fabric.
function jacket(name: string, base: Float32Array, fit: Fit | null) {
  const hinge = name.includes(".L") ? 1.181 : 1.169;
  const radius = 0.058;
  const bend =
    (high: boolean): Warp =>
    (x, y, z) => {
      const drop = Math.max(0, hinge - z);
      const front = ease((0.12 - y) / 0.132);
      const angle = Math.min(drop / radius, 1.31);
      const tail = drop - angle * radius;
      const s = Math.sin(angle),
        c = Math.cos(angle);
      const rise =
        0.27 * Math.max(0, -y - 0.09) +
        0.028 * ease((Math.abs(x) - 0.089) / 0.076) -
        0.013 * ease((0.11 - Math.abs(x)) / 0.04);
      const overKnee = high ? ease(drop / 0.099) * ease((0.055 - y) / 0.117) : 0;
      return [
        x,
        y - front * (radius * (1 - c) + tail * s) + 0.022 * overKnee,
        z + front * (drop - radius * s - tail * c + rise * s * s) + 0.051 * overKnee,
      ];
    };
  const ids = fit ? fit[0].slice() : [];
  const previous = ids.length;
  // The original jacket correction covers the shoulder. Append the hem
  // separately so its knee motion cannot pull on the sleeves.
  for (let i = 0; i < base.length; i += 17) {
    if (base[i + 2] < hinge && base[i + 1] < 0.12) ids.push(i / 17);
  }
  if (previous === ids.length) return fit;
  const chair = new Float32Array(ids.length * 6);
  const crossed = new Float32Array(ids.length * 6);
  if (fit) {
    chair.set(fit[1]);
    crossed.set(fit[2]);
  }
  const raised = new Float32Array((ids.length - previous) * 6);
  const hem = bend(false),
    high = bend(true);
  for (let i = previous; i < ids.length; i++) {
    const start = 17 * ids[i];
    const target = warpVertex(base, start, hem);
    const above = warpVertex(base, start, high);
    for (let k = 0; k < 6; k++) {
      crossed[i * 6 + k] = target[k] - base[start + k];
      raised[(i - previous) * 6 + k] = above[k] - target[k];
    }
  }
  return [ids, chair, crossed, { left: name.includes(".L"), first: previous, raised }] as Fit;
}

export function casualFit(
  name: string,
  base: Float32Array,
  fit: Fit | null,
  rig: Rig,
  pose: Float32Array,
) {
  if (fit && ["Joggers / seat", "Joggers / leg.L", "Joggers / leg.R"].includes(name))
    trousers(name, base, fit, rig, pose);
  if (name.startsWith("Gilet / ") || name.startsWith("Pocket / ") || name.startsWith("Rivet."))
    return jacket(name, base, fit);
  return fit;
}

// Each leg lifts at a different point in the route. Drive its hem from
// the actual knee height so the reverse clip can run at a different pace.
export function hemMotion(left: boolean, rig: Rig, palette: Float32Array, floor: number) {
  if (floor === 0 || floor === 1) return { fold: floor, lift: 0 };
  const at = (name: string) => {
    const joint = rig.joints[name + (left ? ".L" : ".R")];
    return position(palette.subarray(8 * joint.index, 8 * joint.index + 8), joint.pivot);
  };
  const hip = at("thigh"),
    knee = at("shin");
  const height = knee[2] - hip[2];
  return {
    fold: Math.max(floor, ease((height + 0.033) / 0.075)),
    lift: ease((height - (left ? 0.064 : 0.031)) / 0.1),
  };
}
