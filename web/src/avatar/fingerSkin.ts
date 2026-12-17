import type { Rig } from "./mixer";
import { clamp, ease } from "./catalogue";

const difference = (a: number[], b: number[]) => a.map((v, i) => v - b[i]);
const unit = (v: number[]) => {
  const length = Math.hypot(...v);
  return v.map((x) => x / length);
};
const dot = (a: number[], b: number[]) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

// Weights for the shared hand, including the glove, are corrected once on
// upload. No dependence on vertex order, outfit, or the action bending it.
export function fingerSkin(rig: Rig) {
  const hands = new Map<number, (base: Float32Array, i: number) => void>();
  for (const side of [".L", ".R"]) {
    const j = rig.joints;
    const hand = j["hand" + side];
    const names = ["Index", "Middle", "Ring", "Little"];
    const fingers = names.map((name) => j[name + "1" + side]);
    const forward = unit(difference(fingers[1].pivot, hand.pivot));
    const span = difference(fingers[3].pivot, fingers[0].pivot);
    const across = unit(span.map((v, k) => v - forward[k] * dot(span, forward)));
    const centers = fingers.map((f) => dot(f.pivot, across));
    // Blend over the web, from 12 mm inside the palm to the first free ring.
    const bend = (distance: number) => clamp((distance + 0.012) / 0.021);
    // The exported palm extends past the bases of the fingers. Leaving the web
    // rigid there puts a second hinge halfway down the first bone. Distribute
    // its weight between neighbouring knuckles along the curved knuckle line.
    const adjustPalm = (base: Float32Array, i: number) => {
      const first = base[i + 8],
        second = base[i + 9];
      if (base[i + 14]) return;
      const p = [base[i], base[i + 1], base[i + 2]];
      const along = dot(p, forward);
      if (first === hand.index && !base[i + 13]) {
        const x = dot(p, across);
        const k = x < centers[1] ? 0 : x < centers[2] ? 1 : 2;
        const u = ease((x - centers[k]) / (centers[k + 1] - centers[k]));
        const a = fingers[k],
          b = fingers[k + 1];
        const w = bend(along - ((1 - u) * dot(a.pivot, forward) + u * dot(b.pivot, forward)));
        if (!w) return;
        base[i + 9] = a.index;
        base[i + 10] = b.index;
        base[i + 12] = 1 - w;
        base[i + 13] = w * (1 - u);
        base[i + 14] = w * u;
        return;
      }
      // Separate fingers must still be free to point individually.
      if (!base[i + 13]) return;
      const owner = fingers.find((f) => f.index === (first === hand.index ? second : first));
      if (!owner) return;
      const w = bend(along - dot(owner.pivot, forward));
      base[i + 12] = first === owner.index ? w : 1 - w;
      base[i + 13] = 1 - base[i + 12];
    };
    hands.set(hand.index, adjustPalm);
    for (const [k, f] of fingers.entries()) {
      // Ease into the middle joint on both sides. Match the width to each
      // phalanx so the smaller fingers get the same radius in proportion.
      const middle = j[names[k] + "2" + side];
      const segment = difference(middle.pivot, f.pivot);
      const axis = unit(segment);
      const width = 0.44 * Math.hypot(...segment);
      const adjustFinger = (base: Float32Array, i: number) => {
        if (base[i + 8] === f.index && base[i + 9] === hand.index) return adjustPalm(base, i);
        if (
          !base[i + 13] ||
          base[i + 14] ||
          (base[i + 9] !== f.index && base[i + 9] !== middle.index)
        )
          return;
        const p = [base[i], base[i + 1], base[i + 2]];
        const w = clamp(0.5 + dot(difference(p, middle.pivot), axis) / width);
        base[i + 12] = base[i + 8] === middle.index ? w : 1 - w;
        base[i + 13] = 1 - base[i + 12];
      };
      hands.set(f.index, adjustFinger);
      hands.set(middle.index, adjustFinger);
    }
  }
  return (base: Float32Array) => {
    for (let i = 0; i < base.length; i += 17) hands.get(base[i + 8])?.(base, i);
  };
}
