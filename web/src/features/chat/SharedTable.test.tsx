import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { TableContents } from "./SharedTable";
import type { WorldSnapshot } from "@/types";
import { useWorldStore } from "@/stores/useWorldStore";

const gift = { id: "abcdef", title: "Willow", status: "offered" as const, at: "2026-12-10" };
const world = {
  state: { scene_id: 1 }, enabled: true, scenes: [], locations: [{ id: 2, scene_id: 1 }],
  items: [{ id: 1, name: "Mug", location_id: 2, state: { home_vessel: {} },
    home_drink: { name: "tea", remaining_ml: 175, choices: { take: "t" } } }],
  shared_gifts: [gift],
} as unknown as WorldSnapshot;

function show(view: WorldSnapshot, collection = false) {
  return renderToStaticMarkup(<TableContents world={view} collection={collection} />);
}

describe("shared table", () => {
  it("reveals a saved note as text, with actions only on the pending copy", () => {
    const view = structuredClone(world);
    view.items = [];
    view.shared_gifts = [{ ...gift, kind: "note", spot: "the desk", text: "Rain\n<small>" }];
    const html = show(view);
    expect(html).toContain("A note from Aiko");
    expect(html).toContain("Left at the desk");
    expect(html).toContain("Rain\n&lt;small&gt;");
    expect(html).toContain("Keep note");
    expect(html).toContain("No thanks");
    expect(html).not.toContain("drawing.svg");
    view.shared_gifts[0].status = "kept";
    expect(show(view)).toBe("");
    expect(show(view, true)).toContain("Rain");
    expect(show(view, true)).not.toContain("Keep note");
  });

  it("only exposes actions for the current cup and scene", () => {
    expect(show(world)).toContain("Take cup");
    const held = structuredClone(world);
    held.items[0].home_drink!.choices = { sip: "s", finish: "f", return: "r" };
    expect(show(held)).toContain("Sip 75 ml");
    expect(show(held)).toContain("Finish drink");
    expect(show(held)).not.toContain("Take cup");
    held.state.scene_id = 2;
    expect(show(held)).not.toContain("Sip 75 ml");
  });
  it("moves an accepted gift from the live offer into the collection", () => {
    expect(show(world)).toContain("Take gift");
    useWorldStore.getState().setWorld(null);
    useWorldStore.getState().applyWorldPatch({ snapshot: world });
    expect(useWorldStore.getState().world?.shared_gifts).toEqual([gift]);
    useWorldStore.getState().applyWorldPatch({ snapshot: {
      ...world, items: [], shared_gifts: [{ ...gift, status: "kept" }],
    } });
    const received = useWorldStore.getState().world!;
    expect(show(received)).toBe("");
    expect(show(received, true)).toContain("Save drawing");
    expect(show(received, true)).toContain("/api/world/gifts/abcdef/drawing.svg");
    useWorldStore.getState().setWorld(null);
  });
});
