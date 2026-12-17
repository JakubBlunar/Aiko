import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { resolve } from "node:path";
import { expect, it } from "vitest";
import { bytes, decode, position, skinTransform } from "./mixer";
import { casualFit, hemMotion } from "./crossedFit";
import type { Bundle } from "./renderer";
import { visibleInOutfit, wardrobeNotice } from "./wardrobe";

const panels = ["Joggers / seat", "Joggers / leg.L", "Joggers / leg.R"];

it("flags a cached plain motion study and missing artwork", () => {
  const full = panels.map((name) => ({ name, garment: 1, src: "art", art: 0.9 }));
  expect(wardrobeNotice(full)).toBe("");
  expect(wardrobeNotice(full.slice(1))).toContain("preview.json");
  expect(
    wardrobeNotice([...full, { name: "Joggers / seated", garment: 1, src: "", art: 0 }]),
  ).toBeTruthy();
  expect(wardrobeNotice([{ ...full[0], src: "" }, ...full.slice(1)])).toBeTruthy();
});

it("keeps footwear and hair masks independent from the garment selection", () => {
  for (const outfit of ["day", "pajamas", "pajamas_hooded"] as const) {
    for (const bare of [true, false]) {
      expect(visibleInOutfit({ shoes: true }, outfit, bare)).toBe(!bare);
      expect(visibleInOutfit({ bare: true }, outfit, bare)).toBe(bare);
      expect(visibleInOutfit({ hair: true }, outfit, bare)).toBe(outfit !== "pajamas_hooded");
      expect(visibleInOutfit({ garment: 1 }, outfit, bare)).toBe(outfit === "day");
      expect(visibleInOutfit({ garment: 3 }, outfit, bare)).toBe(outfit !== "day");
    }
  }
});

const path = resolve("../app/core/persona/models/aiko/aiko.json.gz");
it("keeps the crossed jogger caps on their own hips without stretching the center seam", () => {
  const rig: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  const pose = decode(rig.seats[1].idles.Resting[0][0]);
  for (const name of panels) {
    const mesh = rig.meshes.find((m) => m.name === name)!;
    const base = decode(mesh.v);
    const [ids, chair, crossed] = mesh.fit!;
    const fit = casualFit(name, base, [ids, decode(chair), decode(crossed)], rig, pose)!;
    expect(fit[1]).toEqual(decode(chair));
    expect(fit[2].every(Number.isFinite)).toBe(true);
    const rest = ids.map((id) => Array.from(base.subarray(id * 17, id * 17 + 3)));
    const moved = ids.map((id, i) =>
      position(
        skinTransform(pose, base, id * 17),
        rest[i].map((x, k) => x + fit[2][6 * i + k]),
      ),
    );
    if (name !== "Joggers / seat") {
      const sign = name.endsWith(".L") ? 1 : -1;
      expect(Math.min(...moved.map((p) => sign * p[0])), name).toBeGreaterThan(-0.012);
    }
    const distance = (a: number[], b: number[]) => Math.hypot(...a.map((v, k) => v - b[k]));
    const index = new Map(ids.map((id, i) => [id, i]));
    const triangles = new Uint16Array(bytes(mesh.i));
    let longest = 0;
    for (let i = 0; i < triangles.length; i++) {
      const a = index.get(triangles[i]);
      const b = index.get(triangles[i % 3 === 2 ? i - 2 : i + 1]);
      if (a === undefined || b === undefined || Math.min(rest[a][2], rest[b][2]) < 0.81) continue;
      longest = Math.max(longest, distance(moved[a], moved[b]) / distance(rest[a], rest[b]));
    }
    expect(longest, name).toBeGreaterThan(0.95);
    expect(longest, name).toBeLessThan(2.2);
  }

  for (const left of [true, false]) {
    const mesh = rig.meshes.find((m) => m.name === "Gilet / back and side" + (left ? ".L" : ".R"))!;
    const [ids, chair, crossed] = mesh.fit!;
    const [vertices, normal, folded, hem] = casualFit(
      mesh.name,
      decode(mesh.v),
      [ids, decode(chair), decode(crossed)],
      rig,
      pose,
    )!;
    expect(new Set(vertices).size).toBe(vertices.length);
    expect(normal.slice(ids.length * 6).every((x) => x === 0)).toBe(true);
    expect(folded.slice(0, ids.length * 6)).toEqual(decode(crossed));
    expect(hem!.raised.every(Number.isFinite)).toBe(true);
    for (const route of [rig.routes[1], rig.routes[2]]) {
      const lifts = route.map(([frame, , fit]) => hemMotion(left, rig, decode(frame), fit[1]).lift);
      expect(lifts[0]).toBe(0);
      expect(lifts.at(-1)).toBe(0);
      expect(Math.max(...lifts)).toBeGreaterThan(0.95);
    }
  }
});

it("binds the installed artwork, pocket trim and both seated fits", () => {
  const { meshes }: Bundle = JSON.parse(gunzipSync(readFileSync(path)).toString("utf8"));
  expect(wardrobeNotice(meshes)).toBe("");
  for (const [outfit, count, shoe, hood] of [
    ["day", 12, "Sneaker / upper.L", null],
    ["pajamas", 3, "Night / mule.L", "Folded hood / back"],
    ["pajamas_hooded", 4, "Night / mule.L", "Hood / cap"],
  ] as const) {
    const visible = meshes.filter((m) => visibleInOutfit(m, outfit, false));
    expect(visible.filter((m) => m.art && m.src)).toHaveLength(count);
    const names = visible.map((m) => m.name);
    expect(names).toContain(shoe);
    if (hood) expect(names).toContain(hood);
    expect(names.filter((n) => panels.includes(n)).sort()).toEqual(
      outfit === "day" ? [...panels].sort() : [],
    );
  }
  const trim = [".L", ".R"].flatMap((side) =>
    ["Thigh / welt", "Thigh / zip ring", "Zip pull", "Drawcord / metal tip", "Night / ankle"].map(
      (part) => part + side,
    ),
  );
  for (const name of [...panels, ...trim]) {
    const mesh = meshes.find((m) => m.name === name)!;
    expect(mesh.fit, name).toBeDefined();
    const [ids, ...samples] = mesh.fit!;
    expect(ids.length).toBeGreaterThan(0);
    const vertices = decode(mesh.v).length / 17;
    expect(ids.every((id) => Number.isInteger(id) && id >= 0 && id < vertices)).toBe(true);
    expect(samples).toHaveLength(2);
    for (const sample of samples) {
      const delta = decode(sample);
      expect(delta.length).toBe(ids.length * 6);
      expect(
        delta.every((x, k) => Number.isFinite(x) && (k % 6 >= 3 || Math.abs(x) < 0.25)),
        name,
      ).toBe(true);
    }
  }
});
