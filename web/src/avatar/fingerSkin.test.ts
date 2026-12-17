import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { resolve } from "node:path";
import { expect, it } from "vitest";
import { Director } from "./director";
import { neutral } from "./catalogue";
import { Mixer, decode, position, skinTransform } from "./mixer";
import type { Bundle } from "./renderer";
import { fingerSkin } from "./fingerSkin";

const path = resolve("../app/core/persona/models/aiko/aiko.json.gz");
const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
const fit = fingerSkin(rig);
const fingers = ["Index", "Middle", "Ring", "Little"];
const gap = (a: number[], b: number[]) => Math.hypot(...a.map((v, k) => v - b[k]));
const mesh = (name: string) => decode(rig.meshes.find((m) => m.name === name)!.v);
const joint = (p: Float32Array, index: number) => p.subarray(8 * index, 8 * index + 8);

function closedHands() {
  const mixer = new Mixer(rig);
  const d = new Director(neutral, () => 0.5);
  d.sample(0, neutral);
  d.cue({ name: "cheer_on" }, 0);
  return mixer.evaluate(d.sample(0.96, neutral)).palette;
}

it("holds each first finger segment straight on both hands across the wardrobe", () => {
  const palette = closedHands();
  for (const name of [
    "Body | continuous",
    "Body | inside casual",
    "Night / skin",
    "Glove / kidskin",
  ]) {
    const base = mesh(name);
    const raw = base.slice();
    fit(base);
    let error = 0;
    const seen = new Set<string>();
    let maxSlip = 0;
    for (let i = 0; i < base.length; i += 17) {
      const sum = base[i + 12] + base[i + 13] + base[i + 14] + base[i + 15];
      const source = raw[i + 12] + raw[i + 13] + raw[i + 14] + raw[i + 15];
      error = Math.max(error, Math.abs(sum - source));
      // First free ring on each digit. Its centreline should already follow
      // the proximal phalanx rather than making another turn toward it.
      if (raw[i + 13] < 0.3) continue;
      const bone = rig.bones[raw[i + 9]];
      if (!/^(Index|Middle|Ring|Little)1\.[LR]$/.test(bone)) continue;
      if (rig.bones[raw[i + 8]] !== "hand" + bone.slice(-2)) continue;
      seen.add(bone);
      const rest = Array.from(base.subarray(i, i + 3));
      const target = position(joint(palette, raw[i + 9]), rest);
      const actual = position(skinTransform(palette, base, i), rest);
      maxSlip = Math.max(maxSlip, gap(actual, target));
    }
    expect(error).toBeLessThan(1e-5);
    expect(seen.size).toBe(name.startsWith("Glove") ? 4 : 8);
    expect(maxSlip, name).toBeLessThan(0.002);
  }
});

it("keeps all separate fingers on their own joints while pointing", () => {
  const v = mesh("Body | continuous"),
    raw = v.slice();
  fit(v);
  for (const side of [".L", ".R"]) {
    const hand = rig.joints["hand" + side].index;
    for (const finger of fingers) {
      const chain = rig.joints[finger + "1" + side].chain;
      const allowed = new Set([hand, ...chain]);
      let count = 0;
      for (let i = 0; i < v.length; i += 17) {
        if (!chain.includes(raw[i + 8]) && !(raw[i + 13] && chain.includes(raw[i + 9]))) continue;
        count++;
        for (let k = 0; k < 4; k++)
          if (v[i + 12 + k] && !allowed.has(v[i + 8 + k]))
            throw Error("Crossed finger weights: " + finger + side);
      }
      expect(count).toBeGreaterThan(0);
    }
  }
});

it("brings the curled fingers together in the palm without splaying the pinky", () => {
  const palette = closedHands();
  for (const side of [".L", ".R"]) {
    const at = (name: string) => {
      const { pivot, index } = rig.joints[name + side];
      return position(joint(palette, index), pivot);
    };
    for (let i = 1; i < fingers.length; i++) {
      const gapAt = (segment: number) =>
        gap(at(fingers[i - 1] + segment), at(fingers[i] + segment));
      // Fingertips should stay in adjacent lanes rather than fan outward
      // or collapse into the same space when a fist closes.
      expect(gapAt(3)).toBeGreaterThan(0.01);
      expect(gapAt(3)).toBeLessThanOrEqual(gapAt(1) + 0.001);
    }
  }
});
