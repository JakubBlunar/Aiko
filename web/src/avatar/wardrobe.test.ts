import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { resolve } from "node:path";
import { expect, it } from "vitest";
import { decode } from "./mixer";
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
