import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import type { WorldSnapshot } from "../../../types";
import { KitchenPanel } from "./KitchenPanel";

it("shows only real plants on this sill and identifies same-name plants individually", () => {
  const sink = { id: 8, slug: "kitchen_sink", location_id: 1, state: {
    kitchen_fixture: true, home_kitchen: { renovation: true, pots: 1, surfaces: {
      windowsill: { capacity: 3 }, counter: { capacity: 3 }, table: { capacity: 2 },
    } },
  } };
  const display = { anchor_id: 8, surface: "windowsill", relation: "on" };
  const basil = { id: 21, name: "Basil", kind: "plant", location_id: 1,
    state: { display, usual_surface: display, stage: "growing" } };
  const world = { state: { scene_id: 2 }, locations: [{ id: 1, scene_id: 2 }],
    items: [sink, basil, { ...basil, id: 31, location_id: 2 }] } as unknown as WorldSnapshot;
  const html = renderToStaticMarkup(<KitchenPanel world={world} choices={[21, 31].map(item_id =>
    ({ item_id, spot: "table", needs_pot: false, token: "token" }))} busy={false} onPlace={() => {}} />);
  expect(html).toContain("1/3");
  expect(html).toContain("#21 · growing");
  expect(html).not.toContain("#31 · growing");
  expect(html).toContain("Basil #31");
  expect(html).toContain("usual spot");
  expect(html).toContain("1 empty pot");
  expect(html).toContain("Aiko hasn’t noticed yet");
});
