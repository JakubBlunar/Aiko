import { expect, it } from "vitest";
import { rigSource } from "./display";

const native = { entry_filename: "", rig_revision: "v1" };
const both = { ...native, entry_filename: "Alexia.model3.json" };

it("boots the shipped rig unless Live2D is selected and installed", () => {
  expect(rigSource(native, "auto")).toBe("bundle");
  expect(rigSource(native, "2d")).toBe("bundle");
  expect(rigSource(both, "auto")).toBe("bundle");
  expect(rigSource(both, "2d")).toBe("live");
  expect(rigSource(both, "3d")).toBe("bundle");
  expect(rigSource(both, "file")).toBe("file");
});

it("keeps older servers and unrelated characters on their own renderer", () => {
  expect(rigSource({ entry_filename: both.entry_filename }, "auto")).toBe("live");
  expect(rigSource({ entry_filename: both.entry_filename }, "3d")).toBe("file");
  expect(rigSource({ ...both, entry_filename: "Other.model3.json" }, "file")).toBe("live");
});
