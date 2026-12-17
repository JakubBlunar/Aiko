import { clamp, ease } from "./catalogue";
import type { Rig } from "./mixer";

type Angles = [number, number, number];

// The export has just one pony bone. Share its lower vertices with a
// runtime tip joint. Keep the braid at the tie and existing blends intact.
export function bindPonyTip(base: Float32Array, rig: Rig) {
  const pony = rig.joints.ponytail;
  for (let i = 0; i < base.length; i += 17) {
    if (base[i + 8] !== pony.index || base[i + 12] !== 1) continue;
    const weight = ease((pony.pivot[2] - base[i + 2] - 0.076) / 0.102);
    if (!weight) continue;
    base[i + 9] = rig.bones.length + 1;
    base[i + 12] = 1 - weight;
    base[i + 13] = weight;
  }
}

// Track pitch, roll and yaw in degrees. The difference between head
// and follower gives an impulse that reverses as the hair swings past.
class Follower {
  private angle = [0, 0, 0];
  private previous = [0, 0, 0];
  private velocity = [0, 0, 0];

  constructor(
    private frequency: number,
    private damping: number,
  ) {}

  follow(target: number[], dt: number) {
    if (dt > 0.5) {
      this.previous = target;
      this.angle = target.slice();
      this.velocity.fill(0);
      return [0, 0, 0];
    }
    const n = Math.ceil(dt * 120);
    const w = this.frequency;
    for (let k = 0; k < n; k++) {
      for (let i = 0; i < 3; i++) {
        const input = this.previous[i] + (target[i] - this.previous[i]) * ((k + 1) / n);
        const a = w * (w * (input - this.angle[i]) - 2 * this.damping * this.velocity[i]);
        this.velocity[i] += a * (dt / n);
        this.angle[i] += this.velocity[i] * (dt / n);
      }
    }
    this.previous = target;
    return target.map((v, i) => clamp(v - this.angle[i], -14, 14));
  }
}

export class HairMotion {
  private root = new Follower(13, 0.59);
  private ends = new Follower(8.5, 0.52);

  sample(angles: number[], dt: number, reduced: boolean) {
    const [pitch, roll] = reduced ? [0, 0] : angles;
    const [p, r, y] = this.root.follow(angles, reduced ? 1 : dt);
    const [pt, rt, yt] = this.ends.follow(angles, reduced ? 1 : dt);
    // The side tie travels forward on one turn and back on the other.
    // Loose ends counter the static tilt so they still hang down.
    const pony: Angles = [
      clamp(0.65 * p - 0.57 * y - 0.28 * pitch, -10, 11),
      clamp(0.74 * r - 0.38 * y - 0.45 * roll, -10, 8),
      -0.5 * y,
    ];
    const tip: Angles = [
      clamp(0.5 * pt - 0.48 * yt - 0.18 * pitch, -10, 10),
      clamp(0.62 * rt - 0.45 * yt - 0.22 * roll, -10, 8),
      -0.32 * yt,
    ];
    const fringe: Angles = [0.13 * p, 0.12 * r + 0.1 * y, -0.12 * y];
    const locks = [1, -1].map((s) => {
      const root: Angles = [
        clamp(0.26 * p - 0.24 * s * y - 0.22 * pitch, -6, 4),
        0.36 * r + 0.32 * y - 0.36 * roll,
        -0.18 * y,
      ];
      const end: Angles = [
        clamp(0.31 * pt - 0.3 * s * yt - 0.19 * pitch, -7, 5),
        0.52 * rt + 0.48 * yt - 0.32 * roll,
        -0.18 * yt,
      ];
      return { root, end };
    });
    return { pony, tip, fringe, locks };
  }
}
